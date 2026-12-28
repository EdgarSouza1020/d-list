"""API da D-LIST: é o que o n8n chama (HTTP, dentro da rede do Docker). Cada chamada roda o
`main.py` como um processo à parte e devolve o que o n8n precisa para enviar os e-mails.

    POST /mensal            analisa, gera os Excel e as planilhas de aprovação; devolve os e-mails
    GET  /anexo             baixa um Excel gerado (para anexar ao e-mail)
    POST /pendencias        quem ainda não respondeu a aprovação; devolve os lembretes
    POST /acompanhamento    atualiza o acompanhamento diário do estoque dos itens aprovados
    POST /mercado           baixa o relatório de mercado do NielsenIQ (export.xlsx)

Só uma execução por vez: se chegar outra, responde 409. Se o main.py falhar, responde 500 com o
fim do log, e o n8n avisa o administrador.
"""

import re
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app import config, envio

RAIZ = Path(__file__).resolve().parent
TIMEOUT_SEGUNDOS = 30 * 60  # a análise leva uns 2 minutos; isto só evita ficar preso para sempre

app = FastAPI(title="D-LIST")
_ocupado = threading.Lock()


def _rodar(*argumentos: str) -> str:
    """Roda `main.py` com os argumentos e devolve o log. Falha com 409 (ocupado) ou 500 (erro)."""
    if not _ocupado.acquire(blocking=False):  # pylint: disable=consider-using-with
        raise HTTPException(409, "Já existe uma execução da D-LIST em andamento. Aguarde.")
    try:
        resultado = subprocess.run(
            [sys.executable, "main.py", *argumentos], cwd=RAIZ, capture_output=True, text=True,
            check=False, timeout=TIMEOUT_SEGUNDOS,
        )
    except subprocess.TimeoutExpired as erro:
        raise HTTPException(500, {"erro": "A execução passou do tempo limite."}) from erro
    finally:
        _ocupado.release()
    log = (resultado.stdout + "\n" + resultado.stderr).strip()
    if resultado.returncode != 0:
        raise HTTPException(500, {"erro": f"main.py {' '.join(argumentos)} falhou",
                                  "detalhes": log[-4000:]})
    return log[-4000:]


@app.get("/")
def status():
    return {"status": "no ar", "em_execucao": _ocupado.locked()}


@app.post("/mensal")
def mensal():
    """A rodada do dia 10: calcula, gera os relatórios e as planilhas de aprovação do mês."""
    log = _rodar("--so-calcular", "--relatorios")
    mes = f"{date.today():%Y-%m}"
    envios = envio.envios_do_mes(mes)
    return {"status": "ok", "mes": mes, "resumo": envio.resumo_do_mes(mes, envios),
            "envios": envios, "log": log}


@app.post("/mercado")
def mercado():
    """Baixa o relatório de mercado do NielsenIQ e troca o export.xlsx (se o novo for válido).
    Demora alguns minutos. Se o download vier errado, o export.xlsx antigo continua valendo."""
    log = _rodar("--mercado")
    resumo = envio.ler_json("mercado.json", {})
    return {"status": "ok", "resumo": {**resumo, "texto": (
        f"Mercado atualizado: {resumo.get('linhas', 0)} linhas, período "
        f"{resumo.get('periodo', '?')}.")}, "log": log}


@app.get("/anexo")
def anexo(mes: str, arquivo: str):
    """Um Excel do mês, para o n8n anexar ao e-mail."""
    caminho = config.RELATORIOS_DIR / mes / arquivo
    if (not re.fullmatch(r"\d{4}-\d{2}", mes) or Path(arquivo).name != arquivo
            or not arquivo.endswith(".xlsx") or not caminho.is_file()):
        raise HTTPException(404, f"Arquivo não encontrado: {mes}/{arquivo}")
    return FileResponse(
        caminho, filename=arquivo,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.post("/pendencias")
def pendencias():
    """Quem ainda não respondeu: uma linha por pessoa, com o e-mail e o HTML do lembrete."""
    log = _rodar("--pendencias")
    lista = envio.pendencias()
    return {"status": "ok", "total": len(lista), "pendencias": lista, "log": log}


@app.post("/acompanhamento")
def acompanhamento():
    """O acompanhamento diário: traz o estoque novo e atualiza os Excel dos itens aprovados.
    Devolve os avisos do dia: um por comprador com loja ativa e sem estoque para bloquear (sem
    ninguém nessa situação, a lista vem vazia e o n8n não envia nada)."""
    log = _rodar("--acompanhamento")
    avisos = envio.ler_avisos()
    return {"status": "ok", "total": len(avisos), "envios": avisos, "log": log}
