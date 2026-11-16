"""Decisões dos gestores sobre cada sugestão de D-LIST, guardadas em SQLite."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from app import config

STATUS = ("aprovado", "recusado", "adiado")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS decisoes (
    bandeira TEXT NOT NULL,
    cod_produto TEXT NOT NULL,
    status TEXT NOT NULL,
    decidido_por TEXT NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    decidido_em TEXT NOT NULL,
    PRIMARY KEY (bandeira, cod_produto)
)
"""
_SCHEMA_RODADAS = """
CREATE TABLE IF NOT EXISTS rodadas (
    bandeira TEXT NOT NULL,
    cod_produto TEXT NOT NULL,
    enviada_em TEXT NOT NULL,
    produto TEXT NOT NULL DEFAULT '',
    gerente TEXT NOT NULL DEFAULT '',
    comprador TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (bandeira, cod_produto, enviada_em)
)
"""
COLUNAS = ["bandeira", "cod_produto", "status", "decidido_por", "motivo", "decidido_em"]


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(db_path)
    conexao.execute(_SCHEMA)
    conexao.execute(_SCHEMA_RODADAS)
    return conexao


def record_decision(
    bandeira: str,
    cod_produto: str,
    status: str,
    decidido_por: str,
    motivo: str = "",
    db_path: Path = config.DECISIONS_DB,
) -> None:
    """Grava (ou troca) a decisão de um SKU em uma bandeira. A última decisão vale."""
    if status not in STATUS:
        raise ValueError(f"Status inválido: {status}")
    if not decidido_por.strip():
        raise ValueError("Informe quem decidiu")
    agora = pd.Timestamp.now().isoformat(timespec="seconds")
    with closing(_connect(db_path)) as conexao:
        conexao.execute(
            "INSERT OR REPLACE INTO decisoes VALUES (?, ?, ?, ?, ?, ?)",
            (bandeira, str(cod_produto), status, decidido_por.strip(), motivo.strip(), agora),
        )
        conexao.commit()


def load_decisions(db_path: Path = config.DECISIONS_DB) -> pd.DataFrame:
    """Todas as decisões registradas."""
    with closing(_connect(db_path)) as conexao:
        return pd.read_sql_query("SELECT * FROM decisoes", conexao)


def record_round(itens: pd.DataFrame, enviada_em: str, db_path: Path = config.DECISIONS_DB) -> int:
    """Registra que estes itens (colunas bandeira, cod_produto, produto, gerente, comprador)
    foram enviados para decisão na data `enviada_em` (AAAA-MM-DD). Rodar de novo no mesmo dia
    não duplica. Devolve quantos itens foram registrados."""
    linhas = [
        (str(l.bandeira), str(l.cod_produto), enviada_em, str(l.produto), str(l.gerente),
         str(l.comprador))
        for l in itens.itertuples()
    ]
    with closing(_connect(db_path)) as conexao:
        conexao.executemany("INSERT OR IGNORE INTO rodadas VALUES (?, ?, ?, ?, ?, ?)", linhas)
        conexao.commit()
    return len(linhas)


def overdue_items(
    hoje: str, prazo_dias: int = config.PRAZO_DECISAO_DIAS, db_path: Path = config.DECISIONS_DB
) -> pd.DataFrame:
    """Itens enviados para decisão que ainda não têm decisão registrada depois do envio.

    Considera só o envio mais recente de cada item. `em_atraso` vale quando já passaram mais de
    `prazo_dias` dias desde o envio.
    """
    with closing(_connect(db_path)) as conexao:
        itens = pd.read_sql_query(
            """
            SELECT r.bandeira, r.cod_produto, r.produto, r.gerente, r.comprador, r.enviada_em
            FROM rodadas r
            WHERE r.enviada_em = (SELECT MAX(enviada_em) FROM rodadas
                                  WHERE bandeira = r.bandeira AND cod_produto = r.cod_produto)
              AND NOT EXISTS (SELECT 1 FROM decisoes d
                              WHERE d.bandeira = r.bandeira AND d.cod_produto = r.cod_produto
                                AND d.decidido_em >= r.enviada_em)
            """,
            conexao,
        )
    dias = (pd.Timestamp(hoje) - pd.to_datetime(itens["enviada_em"])).dt.days
    itens["dias_em_aberto"] = dias
    itens["em_atraso"] = dias > prazo_dias
    return itens.sort_values(["gerente", "dias_em_aberto"], ascending=[True, False]).reset_index(
        drop=True
    )


def approved_items(db_path: Path = config.DECISIONS_DB) -> pd.DataFrame:
    """Itens aprovados para D-LIST, com o produto, o gerente e o comprador do último envio.

    Esses dados vêm do registro da rodada (e não da classificação) porque, depois que o item é
    bloqueado, ele sai da classificação, mas o acompanhamento do estoque continua.
    """
    with closing(_connect(db_path)) as conexao:
        itens = pd.read_sql_query(
            """
            SELECT d.bandeira, d.cod_produto, d.decidido_em, d.decidido_por,
                   COALESCE(r.produto, '') AS produto,
                   COALESCE(r.gerente, 'Sem informação') AS gerente,
                   COALESCE(r.comprador, 'Sem informação') AS comprador
            FROM decisoes d
            LEFT JOIN rodadas r ON r.bandeira = d.bandeira AND r.cod_produto = d.cod_produto
             AND r.enviada_em = (SELECT MAX(enviada_em) FROM rodadas
                                 WHERE bandeira = d.bandeira AND cod_produto = d.cod_produto)
            WHERE d.status = 'aprovado'
            ORDER BY d.decidido_em
            """,
            conexao,
        )
    return itens
