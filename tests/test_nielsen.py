import time

import pandas as pd
import pytest

from app import nielsen
from app.nielsen import NielsenError


def _relatorio(canal="L4L AS Int SC", linhas=2):
    return pd.DataFrame({
        "Markets": [canal] * linhas, "Periods": "Latest 52 Wks W/E 14/11/26",
        "Categorias Scantrack": "AZEITE", "Barcode": ["7891000100103", "7891000100110"][:linhas],
        "Vendas Valor": 100.0, "Vendas Unidades": 10.0,
    })


def test_instala_o_relatorio_valido_guarda_o_historico_e_troca_o_export(tmp_path):
    baixado = tmp_path / "baixado.xlsx"
    _relatorio().to_excel(baixado, index=False)
    destino = tmp_path / "input" / "export.xlsx"
    destino.parent.mkdir()
    destino.write_bytes(b"antigo")

    resumo = nielsen.instalar(baixado, destino, tmp_path / "historico")

    assert resumo["linhas"] == 2 and resumo["periodo"] == "Latest 52 Wks W/E 14/11/26"
    assert destino.read_bytes() == baixado.read_bytes()  # trocou
    assert len(list((tmp_path / "historico").glob("export_*.xlsx"))) == 1
    assert not list(destino.parent.glob("*.tmp"))


def test_arquivo_errado_nao_troca_o_export_antigo(tmp_path):
    baixado = tmp_path / "baixado.xlsx"
    _relatorio(canal="Outro Canal").to_excel(baixado, index=False)  # o canal não é conhecido
    destino = tmp_path / "export.xlsx"
    destino.write_bytes(b"antigo")

    with pytest.raises(NielsenError, match="não é o relatório esperado"):
        nielsen.instalar(baixado, destino, tmp_path / "historico")

    assert destino.read_bytes() == b"antigo"
    assert not (tmp_path / "historico").exists()


def test_espera_o_download_terminar_antes_de_devolver_o_arquivo(tmp_path):
    (tmp_path / "relatorio.xlsx.crdownload").write_bytes(b"parcial")
    with pytest.raises(NielsenError, match="não terminou"):
        nielsen.esperar_download(tmp_path, timeout=1)  # ainda baixando

    (tmp_path / "relatorio.xlsx.crdownload").unlink()
    (tmp_path / "relatorio.xlsx").write_bytes(b"completo")
    inicio = time.time()

    assert nielsen.esperar_download(tmp_path, timeout=10).name == "relatorio.xlsx"
    assert time.time() - inicio < 5


def test_sem_usuario_e_senha_a_raspagem_nem_comeca(monkeypatch):
    monkeypatch.delenv("NIELSEN_USUARIO", raising=False)
    monkeypatch.setenv("NIELSEN_SENHA", "x")

    with pytest.raises(NielsenError, match="NIELSEN_USUARIO"):
        nielsen.credenciais()
