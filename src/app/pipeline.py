"""Ponto de entrada único para automação (n8n, cron, Agendador de Tarefas).

Comandos:
    python -m app.pipeline quinzenal             traz o parquet de vendas, recalcula tudo e gera
                                                 os pacotes por pessoa e os dossiês
    python -m app.pipeline quinzenal --sem-calculo   só gera os arquivos, com o último cálculo
    python -m app.pipeline importar ARQUIVO      registra as decisões de um arquivo de gerente
    python -m app.pipeline lembretes             quem passou do prazo de decisão (rodar todo dia)
    python -m app.pipeline diario                traz o parquet de estoque, guarda a foto do dia
                                                 e gera o acompanhamento dos itens aprovados

A ÚLTIMA linha do stdout é sempre um JSON com o resultado (o que o fluxo precisa ler). Os logs
vão para o stderr e para `<dados>/logs/pipeline_<data>.log`.
Código de saída: 0 = ok, 1 = falha inesperada, 2 = arquivo de decisões com erros (o JSON traz a
lista, para o fluxo devolver ao gerente).
"""

import argparse
import contextlib
import json
import logging
import os
import sys
import traceback
from datetime import date
from pathlib import Path

import pandas as pd

from app import config
from app.contacts import assign_managers, attach_emails, load_contacts
from app.decisions import approved_items, load_decisions, overdue_items, record_round
from app.dossier import generate_dossiers
from app.fetch import fetch_source
from app.followup import stock_history, write_followups
from app.history import ARQUIVOS_DIARIOS, ingest_snapshot
from app.import_decisions import import_decisions
from app.report import pending_priorities, write_packages
from app.stock import latest_stock

log = logging.getLogger("d-list")


def _hoje() -> str:
    return f"{date.today():%Y-%m-%d}"


def _salvar_manifest(pasta: Path, resumo: dict) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "manifest.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ---------------------------------------------------------------------------- quinzenal
def build_deliverables(
    result: pd.DataFrame, series: pd.DataFrame, market: pd.DataFrame, decisions: pd.DataFrame,
    pasta: Path, as_of: pd.Timestamp | None = None, contatos: dict | None = None,
    db_path: Path = config.DECISIONS_DB,
) -> dict:
    """Gera os dossiês e os pacotes por papel em `pasta`, registra a rodada (para o prazo de
    decisão) e grava o manifest.json."""
    contatos = contatos if contatos is not None else load_contacts()
    result = assign_managers(result, contatos)
    listadas = pending_priorities(result, decisions, as_of)
    alvo = listadas[["bandeira", "cod_produto"]].merge(result, on=["bandeira", "cod_produto"])
    dossies = generate_dossiers(alvo, result, series, market, pasta / "dossies", as_of)
    pacotes = write_packages(listadas, series, pasta, as_of, dossies)
    sem_email = attach_emails(pacotes, contatos)
    record_round(listadas, _hoje(), db_path)
    resumo = {
        "status": "ok",
        "data": _hoje(),
        "pasta": str(pasta),
        "itens_para_decidir": len(listadas),
        "prazo_decisao_dias": config.PRAZO_DECISAO_DIAS,
        "dossies": len(dossies),
        "sem_responsavel": sum(p["itens"] for p in pacotes
                               if p["sem_responsavel"] and p["papel"] == "gerente"),
        "sem_email": sem_email,
        "pacotes": pacotes,
    }
    _salvar_manifest(pasta, resumo)
    return resumo


def run_quinzenal(recalcular: bool = True) -> dict:
    """Traz as vendas, recalcula (opcional) e gera os pacotes e os dossiês do dia."""
    fonte = fetch_source("venda")
    if recalcular:
        from app import main as calculo  # pylint: disable=import-outside-toplevel

        log.info("Recalculando a classificação...")
        with contextlib.redirect_stdout(sys.stderr):
            calculo.main()
    log.info("Gerando pacotes e dossiês...")
    resumo = build_deliverables(
        pd.read_parquet(config.RESULT_PATH),
        pd.read_parquet(config.SERIES_PATH),
        pd.read_parquet(config.MARKET_PATH),
        load_decisions(),
        config.OUTPUT_DIR / "reunioes" / _hoje(),
    )
    resumo["fonte_vendas"] = fonte
    resumo["avisos"] = fonte["avisos"]
    _salvar_manifest(Path(resumo["pasta"]), resumo)
    return resumo


# ---------------------------------------------------------------------------- importar
def run_importar(arquivo: Path) -> tuple[dict, int]:
    """Registra as decisões de um arquivo. Devolve (json, código de saída)."""
    try:
        quantidade = import_decisions(arquivo)
    except ValueError as erro:
        problemas = [linha.lstrip("- ") for linha in str(erro).splitlines()[1:]]
        return {"status": "erro_validacao", "arquivo": str(arquivo), "erros": problemas}, 2
    return {"status": "ok", "arquivo": str(arquivo), "decisoes": quantidade}, 0


# ---------------------------------------------------------------------------- lembretes
def build_reminders(
    hoje: str, contatos: dict, db_path: Path = config.DECISIONS_DB,
    prazo_dias: int = config.PRAZO_DECISAO_DIAS,
) -> dict:
    """Um lembrete por gerente com itens além do prazo (e os compradores em cópia)."""
    itens = overdue_items(hoje, prazo_dias, db_path)
    atrasados = itens[itens["em_atraso"]]
    lembretes = []
    for gerente, parte in atrasados.groupby("gerente"):
        copias = sorted({e for c in parte["comprador"] for e in
                         ([contatos["compradores"][c]] if c in contatos["compradores"] else [])})
        email = contatos["gerentes"].get(gerente)
        lembretes.append(
            {
                "gerente": gerente,
                "email": [email] if email else [],
                "cc": copias,
                "itens_em_atraso": len(parte),
                "dias_max_em_aberto": int(parte["dias_em_aberto"].max()),
                "itens": [
                    {"bandeira": l.bandeira, "cod_produto": l.cod_produto, "produto": l.produto,
                     "comprador": l.comprador, "dias_em_aberto": int(l.dias_em_aberto)}
                    for l in parte.itertuples()
                ],
            }
        )
    return {
        "status": "ok", "data": hoje, "prazo_dias": prazo_dias,
        "itens_no_prazo": int((~itens["em_atraso"]).sum()),
        "lembretes": lembretes,
        "sem_email": [f"gerente: {l['gerente']}" for l in lembretes if not l["email"]],
    }


def run_lembretes() -> dict:
    return build_reminders(_hoje(), load_contacts())


# ---------------------------------------------------------------------------- diário
def build_followup(
    stock: pd.DataFrame, approved: pd.DataFrame, historico: pd.DataFrame, pasta: Path,
    contatos: dict, hoje: pd.Timestamp | None = None,
) -> dict:
    """Gera o acompanhamento diário de estoque dos aprovados e grava o manifest.json."""
    pacotes = write_followups(approved, stock, historico, pasta, hoje)
    sem_email = attach_emails(pacotes, contatos)
    resumo = {
        "status": "ok", "data": _hoje(), "pasta": str(pasta),
        "itens_aprovados": len(approved), "sem_email": sem_email, "pacotes": pacotes,
    }
    if pacotes:
        _salvar_manifest(pasta, resumo)
    return resumo


def run_diario() -> dict:
    """Traz o estoque do dia, guarda a foto no histórico e gera o acompanhamento."""
    fonte = fetch_source("estoque")
    destino = ingest_snapshot(config.INPUT_DIR / ARQUIVOS_DIARIOS["estoque"], "estoque")
    log.info("estoque: foto guardada em %s", destino)
    aprovados = approved_items()
    resumo = build_followup(
        latest_stock(), aprovados, stock_history(config.HISTORY_DIR, aprovados),
        config.OUTPUT_DIR / "acompanhamento" / _hoje(), load_contacts(),
    )
    resumo.update(foto=str(destino), fonte_estoque=fonte, avisos=fonte["avisos"])
    return resumo


# ---------------------------------------------------------------------------- infraestrutura
class _Trava:
    """Impede duas execuções ao mesmo tempo (o n8n pode disparar de novo se a primeira demorar)."""

    def __init__(self) -> None:
        self.caminho = config.DATA_DIR / ".pipeline.lock"

    def __enter__(self) -> "_Trava":
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        try:
            descritor = os.open(self.caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError(
                f"Já existe uma execução em andamento ({self.caminho}). Se não houver, apague "
                "esse arquivo."
            ) from None
        os.close(descritor)
        return self

    def __exit__(self, *_) -> None:
        self.caminho.unlink(missing_ok=True)


def _configurar_log() -> None:
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)
    log.handlers.clear()  # evita logs duplicados se a função for chamada de novo
    for destino in (
        logging.StreamHandler(sys.stderr),
        logging.FileHandler(config.LOGS_DIR / f"pipeline_{date.today():%Y-%m-%d}.log",
                            encoding="utf-8"),
    ):
        destino.setFormatter(formato)
        log.addHandler(destino)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Automação do D-LIST.")
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("diario")
    comandos.add_parser("lembretes")
    quinzenal = comandos.add_parser("quinzenal")
    quinzenal.add_argument("--sem-calculo", action="store_true")
    importar = comandos.add_parser("importar")
    importar.add_argument("arquivo", type=Path)
    args = parser.parse_args(argv)

    _configurar_log()
    codigo = 0
    try:
        with _Trava():
            if args.comando == "diario":
                resultado = run_diario()
            elif args.comando == "lembretes":
                resultado = run_lembretes()
            elif args.comando == "quinzenal":
                resultado = run_quinzenal(recalcular=not args.sem_calculo)
            else:
                resultado, codigo = run_importar(args.arquivo)
    except Exception as erro:  # pylint: disable=broad-exception-caught
        log.error("Falha: %s\n%s", erro, traceback.format_exc())
        resultado, codigo = {"status": "erro", "mensagem": str(erro)}, 1
    print(json.dumps(resultado, ensure_ascii=False))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
