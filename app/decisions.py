"""Decisões dos gestores sobre cada sugestão de D-LIST, guardadas em SQLite."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from app import config

STATUS = ("aprovado", "recusado", "adiado")
PARECERES = ("de acordo", "discordo")  # parecer do comprador; a decisão final é do gerente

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
    gerente_enviada_em TEXT,
    PRIMARY KEY (bandeira, cod_produto, enviada_em)
)
"""
_SCHEMA_PARECERES = """
CREATE TABLE IF NOT EXISTS pareceres (
    bandeira TEXT NOT NULL,
    cod_produto TEXT NOT NULL,
    comprador TEXT NOT NULL,
    parecer TEXT NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    parecer_em TEXT NOT NULL,
    PRIMARY KEY (bandeira, cod_produto)
)
"""
COLUNAS = ["bandeira", "cod_produto", "status", "decidido_por", "motivo", "decidido_em"]


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(db_path)
    conexao.execute(_SCHEMA)
    conexao.execute(_SCHEMA_RODADAS)
    conexao.execute(_SCHEMA_PARECERES)
    colunas = {linha[1] for linha in conexao.execute("PRAGMA table_info(rodadas)")}
    if "gerente_enviada_em" not in colunas:  # banco criado antes dessa coluna existir
        conexao.execute("ALTER TABLE rodadas ADD COLUMN gerente_enviada_em TEXT")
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
        conexao.executemany(
            "INSERT OR IGNORE INTO rodadas "
            "(bandeira, cod_produto, enviada_em, produto, gerente, comprador) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            linhas,
        )
        conexao.commit()
    return len(linhas)


def mark_sent_to_manager(
    itens: pd.DataFrame, enviada_em: str, db_path: Path = config.DECISIONS_DB
) -> None:
    """Marca que o arquivo consolidado (com os pareceres) foi para o gerente nesta data. É daqui
    que conta o prazo de decisão do gerente. Vale para o envio mais recente de cada item."""
    with closing(_connect(db_path)) as conexao:
        for linha in itens.itertuples():
            conexao.execute(
                """
                UPDATE rodadas SET gerente_enviada_em = ?
                WHERE bandeira = ? AND cod_produto = ?
                  AND enviada_em = (SELECT MAX(enviada_em) FROM rodadas
                                    WHERE bandeira = ? AND cod_produto = ?)
                """,
                (enviada_em, str(linha.bandeira), str(linha.cod_produto),
                 str(linha.bandeira), str(linha.cod_produto)),
            )
        conexao.commit()


_ULTIMO_ENVIO = """
    r.enviada_em = (SELECT MAX(enviada_em) FROM rodadas
                    WHERE bandeira = r.bandeira AND cod_produto = r.cod_produto)
"""


def _com_dias(itens: pd.DataFrame, coluna: str, hoje: str, prazo_dias: int) -> pd.DataFrame:
    dias = (pd.Timestamp(hoje) - pd.to_datetime(itens[coluna])).dt.days
    itens["dias_em_aberto"] = dias
    itens["em_atraso"] = dias > prazo_dias
    return itens


def overdue_items(
    hoje: str, prazo_dias: int = config.PRAZO_DECISAO_DIAS, db_path: Path = config.DECISIONS_DB
) -> pd.DataFrame:
    """Itens que já foram para o gerente e ainda não têm decisão registrada.

    Considera só o envio mais recente de cada item. O prazo conta a partir do envio do arquivo
    consolidado ao gerente; `em_atraso` vale quando passaram mais de `prazo_dias` dias.
    """
    with closing(_connect(db_path)) as conexao:
        itens = pd.read_sql_query(
            f"""
            SELECT r.bandeira, r.cod_produto, r.produto, r.gerente, r.comprador, r.enviada_em,
                   r.gerente_enviada_em
            FROM rodadas r
            WHERE {_ULTIMO_ENVIO} AND r.gerente_enviada_em IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM decisoes d
                              WHERE d.bandeira = r.bandeira AND d.cod_produto = r.cod_produto
                                AND d.decidido_em >= r.enviada_em)
            """,
            conexao,
        )
    itens = _com_dias(itens, "gerente_enviada_em", hoje, prazo_dias)
    return itens.sort_values(["gerente", "dias_em_aberto"], ascending=[True, False]).reset_index(
        drop=True
    )


def record_parecer(
    bandeira: str, cod_produto: str, comprador: str, parecer: str, motivo: str = "",
    db_path: Path = config.DECISIONS_DB,
) -> None:
    """Grava o parecer do comprador sobre um item. Discordar exige motivo."""
    if parecer not in PARECERES:
        raise ValueError(f"Parecer inválido: {parecer}")
    if parecer == "discordo" and not motivo.strip():
        raise ValueError("Discordar exige o motivo")
    if not comprador.strip():
        raise ValueError("Informe o comprador")
    agora = pd.Timestamp.now().isoformat(timespec="seconds")
    with closing(_connect(db_path)) as conexao:
        conexao.execute(
            "INSERT OR REPLACE INTO pareceres VALUES (?, ?, ?, ?, ?, ?)",
            (bandeira, str(cod_produto), comprador.strip(), parecer, motivo.strip(), agora),
        )
        conexao.commit()


def round_opinions(db_path: Path = config.DECISIONS_DB) -> pd.DataFrame:
    """Pareceres dados DEPOIS do último envio de cada item (parecer de rodada antiga não vale)."""
    with closing(_connect(db_path)) as conexao:
        return pd.read_sql_query(
            f"""
            SELECT p.bandeira, p.cod_produto, p.comprador, p.parecer, p.motivo, p.parecer_em
            FROM pareceres p
            JOIN rodadas r ON r.bandeira = p.bandeira AND r.cod_produto = p.cod_produto
            WHERE {_ULTIMO_ENVIO} AND p.parecer_em >= r.enviada_em
            """,
            conexao,
        )


def overdue_opinions(
    hoje: str, prazo_dias: int, db_path: Path = config.DECISIONS_DB
) -> pd.DataFrame:
    """Itens enviados aos compradores, ainda sem parecer e que não foram para o gerente."""
    with closing(_connect(db_path)) as conexao:
        itens = pd.read_sql_query(
            f"""
            SELECT r.bandeira, r.cod_produto, r.produto, r.gerente, r.comprador, r.enviada_em
            FROM rodadas r
            WHERE {_ULTIMO_ENVIO} AND r.gerente_enviada_em IS NULL
              AND NOT EXISTS (SELECT 1 FROM pareceres p
                              WHERE p.bandeira = r.bandeira AND p.cod_produto = r.cod_produto
                                AND p.parecer_em >= r.enviada_em)
              AND NOT EXISTS (SELECT 1 FROM decisoes d
                              WHERE d.bandeira = r.bandeira AND d.cod_produto = r.cod_produto
                                AND d.decidido_em >= r.enviada_em)
            """,
            conexao,
        )
    itens = _com_dias(itens, "enviada_em", hoje, prazo_dias)
    return itens.sort_values(["comprador", "dias_em_aberto"], ascending=[True, False]).reset_index(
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
