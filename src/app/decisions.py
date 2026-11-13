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
COLUNAS = ["bandeira", "cod_produto", "status", "decidido_por", "motivo", "decidido_em"]


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(db_path)
    conexao.execute(_SCHEMA)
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
