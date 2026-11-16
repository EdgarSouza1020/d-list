import os
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from app import fetch as fetch_mod
from app.fetch import FetchError, ensure_mounted, fetch, latest_file


def _parquet(caminho, linhas=3, mtime=None):
    pd.DataFrame({"a": range(linhas)}).to_parquet(caminho)
    if mtime is not None:
        os.utime(caminho, (mtime, mtime))
    return caminho


def test_pega_o_arquivo_mais_recente_e_ignora_temporarios(tmp_path):
    agora = time.time()
    _parquet(tmp_path / "vendas_antigo.parquet", mtime=agora - 5000)
    novo = _parquet(tmp_path / "vendas_novo.parquet", mtime=agora)
    _parquet(tmp_path / "~$lock.parquet", mtime=agora + 100)

    assert latest_file(tmp_path, "*.parquet") == novo


def test_pasta_inexistente_ou_vazia_da_erro_claro(tmp_path):
    with pytest.raises(FetchError, match="CIFS está montado"):
        latest_file(tmp_path / "nao_existe", "*.parquet")
    with pytest.raises(FetchError, match="Nenhum arquivo"):
        latest_file(tmp_path, "*.parquet")


def test_copia_valida_e_nao_deixa_temporario(tmp_path):
    origem = tmp_path / "rede"
    origem.mkdir()
    _parquet(origem / "a.parquet", linhas=5)
    destino = tmp_path / "input" / "vendas.parquet"

    r = fetch(origem, "*.parquet", destino)

    assert r["copiado"] and r["linhas"] == 5 and destino.exists()
    assert not list(destino.parent.glob("*.tmp"))


def test_segunda_busca_sem_novidade_nao_copia_de_novo(tmp_path):
    origem = tmp_path / "rede"
    origem.mkdir()
    _parquet(origem / "a.parquet")
    destino = tmp_path / "vendas.parquet"
    fetch(origem, "*.parquet", destino)

    assert fetch(origem, "*.parquet", destino)["copiado"] is False


def test_arquivo_novo_substitui_o_antigo(tmp_path):
    origem = tmp_path / "rede"
    origem.mkdir()
    _parquet(origem / "a.parquet", linhas=3, mtime=time.time() - 1000)
    destino = tmp_path / "vendas.parquet"
    fetch(origem, "*.parquet", destino)
    _parquet(origem / "b.parquet", linhas=9)

    r = fetch(origem, "*.parquet", destino)

    assert r["copiado"] and r["linhas"] == 9


def test_arquivo_invalido_nao_substitui_o_input_bom(tmp_path):
    origem = tmp_path / "rede"
    origem.mkdir()
    destino = tmp_path / "vendas.parquet"
    _parquet(destino, linhas=4)
    (origem / "quebrado.parquet").write_text("isto não é um parquet")

    with pytest.raises(FetchError, match="não é um parquet válido"):
        fetch(origem, "*.parquet", destino)

    assert pd.read_parquet(destino).shape[0] == 4
    assert not list(tmp_path.glob("*.tmp"))


def test_avisa_quando_o_arquivo_do_gestor_esta_velho(tmp_path):
    origem = tmp_path / "rede"
    origem.mkdir()
    _parquet(origem / "a.parquet", mtime=time.time() - 5 * 86400)

    r = fetch(origem, "*.parquet", tmp_path / "e.parquet", hoje=datetime.now() + timedelta(0))

    assert any("há 5 dias" in a for a in r["avisos"])


def test_ensure_mounted_sem_ponto_nao_faz_nada_e_com_ponto_montado_nao_chama_mount(
    tmp_path, monkeypatch
):
    ensure_mounted(None)
    chamadas = []
    monkeypatch.setattr(fetch_mod.os.path, "ismount", lambda _p: True)
    monkeypatch.setattr(fetch_mod.subprocess, "run", lambda *a, **k: chamadas.append(a))

    ensure_mounted(tmp_path)

    assert not chamadas


def test_ensure_mounted_tenta_montar_e_falha_com_mensagem_util(tmp_path, monkeypatch):
    resultado = SimpleNamespace(returncode=32, stderr="mount error(13): Permission denied")

    monkeypatch.setattr(fetch_mod.os.path, "ismount", lambda _p: False)
    monkeypatch.setattr(fetch_mod.subprocess, "run", lambda *a, **k: resultado)

    with pytest.raises(FetchError, match="Permission denied"):
        ensure_mounted(tmp_path)
