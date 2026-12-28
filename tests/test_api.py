from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api
from app import config, envio

cliente = TestClient(api.app)


def test_anexo_devolve_o_excel_do_mes():
    pasta = config.RELATORIOS_DIR / "2026-12"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "D-LIST 2026-12 - Diretoria.xlsx").write_bytes(b"xlsx")

    resposta = cliente.get("/anexo", params={"mes": "2026-12",
                                             "arquivo": "D-LIST 2026-12 - Diretoria.xlsx"})

    assert resposta.status_code == 200 and resposta.content == b"xlsx"


@pytest.mark.parametrize("mes, arquivo", [
    ("2026-12", "../../segredo.xlsx"),        # não sai da pasta do mês
    ("..", "D-LIST 2026-12 - Diretoria.xlsx"),  # o mês tem formato fixo
    ("2026-12", "nao_existe.xlsx"),
    ("2026-12", "manifest.csv"),               # só Excel
])
def test_anexo_recusa_o_que_nao_e_excel_do_mes(mes, arquivo):
    assert cliente.get("/anexo", params={"mes": mes, "arquivo": arquivo}).status_code == 404


def test_falha_do_main_vira_erro_500_com_o_fim_do_log(monkeypatch):
    resultado = SimpleNamespace(returncode=1, stdout="",
                                stderr="ERROR as vendas vão só até 10/2026")
    monkeypatch.setattr(api.subprocess, "run", lambda *a, **k: resultado)

    resposta = cliente.post("/acompanhamento")

    assert resposta.status_code == 500
    assert "vendas vão só até 10/2026" in resposta.json()["detail"]["detalhes"]


def test_segunda_execucao_ao_mesmo_tempo_recebe_409():
    api._ocupado.acquire()  # pylint: disable=protected-access,consider-using-with
    try:
        assert cliente.post("/pendencias").status_code == 409
    finally:
        api._ocupado.release()  # pylint: disable=protected-access


def test_envios_do_mes_trazem_o_corpo_html_e_o_resumo_aponta_quem_esta_sem_email():
    pasta = config.ENVIO_DIR / "2026-11"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "a.html").write_text("<p>oi</p>", encoding="utf-8")
    pd.DataFrame([{"tipo": "comprador", "destinatario": "Ana", "email": "ana@x.com",
                   "assunto": "A", "anexo": "a.xlsx", "corpo_html": "a.html",
                   "planilha_aprovacao": "p.xlsx", "mes": "2026-11", "itens_sugeridos": 2,
                   "estoque_parado": 10.5},
                  {"tipo": "comprador", "destinatario": "Bia", "email": "", "assunto": "B",
                   "anexo": "a.xlsx", "corpo_html": "a.html", "planilha_aprovacao": "p.xlsx",
                   "mes": "2026-11", "itens_sugeridos": 0, "estoque_parado": 0.0},
                  ]).to_csv(pasta / "manifest.csv", index=False, sep=";", encoding="utf-8-sig")

    envios = envio.envios_do_mes("2026-11")
    resumo = envio.resumo_do_mes("2026-11", envios)

    assert envios[0]["corpo_html"] == "<p>oi</p>" and envios[0]["itens_sugeridos"] == 2
    assert resumo["total"] == 2 and resumo["com_email"] == 1 and resumo["sem_email"] == ["Bia"]
    assert "Bia" in resumo["texto"]


def test_lembrete_de_pendencia_traz_nome_e_quantidades():
    linha = {"tipo": "comprador", "destinatario": "Ana Souza", "itens_pendentes": 3,
             "total_itens": 10, "aprovados": 5, "rejeitados": 2}

    html = envio.corpo_pendencia(linha)

    assert "Olá, Ana!" in html and "<b>3</b> de <b>10</b>" in html
    assert "sua planilha de aprovação" in html
    assert "as planilhas de aprovação" in envio.corpo_pendencia({**linha, "tipo": "gerente"})


def test_acompanhamento_devolve_os_avisos_do_dia(monkeypatch):
    monkeypatch.setattr(api, "_rodar", lambda *argumentos: "ok")
    envio.gravar_avisos([{"destinatario": "Ana", "email": "ana@x.com", "assunto": "A",
                          "lojas_bloquear": 2, "corpo_html": "<p>x</p>"}])

    resposta = cliente.post("/acompanhamento").json()

    assert resposta["total"] == 1 and resposta["envios"][0]["destinatario"] == "Ana"
    envio.gravar_avisos([])
    assert cliente.post("/acompanhamento").json()["envios"] == []


def test_mercado_devolve_o_resumo_do_download(monkeypatch):
    monkeypatch.setattr(api, "_rodar", lambda *argumentos: "ok")
    envio.gravar_json("mercado.json", {"linhas": 1234, "periodo": "Latest 52 Wks"})

    resposta = cliente.post("/mercado").json()

    assert resposta["status"] == "ok" and resposta["resumo"]["linhas"] == 1234
    assert "1234 linhas" in resposta["resumo"]["texto"]
