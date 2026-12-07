"""Acompanhamento diário do estoque dos itens aprovados para a D-LIST, por loja.

Para cada item aprovado (comprador e gerente), mostra em cada loja da bandeira se ele está ativo ou
bloqueado e quanto estoque sobra. Lê o mesmo parquet de estoque do gestor (atualizado todo dia).
"""

import pandas as pd

from app import config
from app.data_io import gravar_parquet
from app.stock import ATIVO, _com_bandeira

FALTA_BLOQUEAR = "Ativo: falta bloquear"
BLOQUEADO_COM_ESTOQUE = "Bloqueado com estoque"
ENCERRADO = "Bloqueado sem estoque"
SITUACOES = (FALTA_BLOQUEAR, BLOQUEADO_COM_ESTOQUE, ENCERRADO)
CHAVE_LOJA = ["bandeira", "cod_produto", "loja"]


def _situacao(status: str, estoque: float) -> str:
    if status.strip() == ATIVO:
        return FALTA_BLOQUEAR
    return BLOQUEADO_COM_ESTOQUE if estoque > 0 else ENCERRADO


def por_loja(aprovados: pd.DataFrame, estoque: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por item aprovado e loja da bandeira dele, com o status e o estoque do dia."""
    lojas = _com_bandeira(estoque).rename(columns={"idunidade": "loja"})
    itens = aprovados[["bandeira", "cod_produto", "produto", "subgrupo", "comprador", "gerente",
                       "mes_lista"]]
    t = itens.merge(lojas[["bandeira", "cod_produto", "loja", "data", "status", "estoque",
                           "custo_estoque"]], on=["bandeira", "cod_produto"], how="inner")
    t["estoque"] = t["estoque"].fillna(0.0)
    t["valor"] = t["estoque"].clip(lower=0) * t["custo_estoque"].fillna(0.0)
    t["situacao"] = [_situacao(s, e) for s, e in zip(t["status"], t["estoque"])]
    return t.sort_values(["comprador", "produto", "bandeira", "loja"]).reset_index(drop=True)


def atualizar_historico(lojas: pd.DataFrame, caminho=None) -> pd.DataFrame:
    """Guarda a foto do dia (a data vem do próprio arquivo de estoque) e devolve o histórico.
    Rodar de novo no mesmo dia substitui a foto do dia."""
    caminho = caminho or config.HISTORICO_ESTOQUE_PATH
    foto = lojas[CHAVE_LOJA + ["data", "estoque"]]
    if caminho.exists():
        antigo = pd.read_parquet(caminho)
        foto = pd.concat([antigo[~antigo["data"].isin(foto["data"].unique())], foto])
    foto = foto.sort_values("data").reset_index(drop=True)
    gravar_parquet(foto, caminho)
    return foto


def com_variacao(lojas: pd.DataFrame, historico: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta o estoque da primeira foto de cada item na loja e a variação até hoje."""
    primeira = historico.sort_values("data").drop_duplicates(CHAVE_LOJA).rename(
        columns={"estoque": "estoque_inicial", "data": "data_inicial"})
    t = lojas.merge(primeira[CHAVE_LOJA + ["estoque_inicial", "data_inicial"]], on=CHAVE_LOJA,
                    how="left")
    t["estoque_inicial"] = t["estoque_inicial"].fillna(t["estoque"])
    t["variacao"] = t["estoque"] - t["estoque_inicial"]
    return t


def por_item(lojas: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por item aprovado: em quantas lojas falta bloquear, onde sobra estoque e quanto."""
    chave = ["bandeira", "cod_produto", "produto", "subgrupo", "comprador", "gerente"]
    t = lojas.assign(
        falta=lojas["situacao"] == FALTA_BLOQUEAR,
        com_estoque=lojas["situacao"] == BLOQUEADO_COM_ESTOQUE,
        encerrada=lojas["situacao"] == ENCERRADO,
    )
    return t.groupby(chave, as_index=False).agg(
        lojas=("loja", "nunique"), falta=("falta", "sum"), com_estoque=("com_estoque", "sum"),
        encerradas=("encerrada", "sum"), estoque=("estoque", "sum"), valor=("valor", "sum"),
        estoque_inicial=("estoque_inicial", "sum"), variacao=("variacao", "sum"),
    ).sort_values("valor", ascending=False).reset_index(drop=True)


def resumo_por(lojas: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Totais por `coluna` (bandeira, comprador ou gerente)."""
    itens = por_item(lojas)
    return itens.groupby(coluna, as_index=False).agg(
        itens=("cod_produto", "size"), falta=("falta", "sum"), com_estoque=("com_estoque", "sum"),
        estoque=("estoque", "sum"), valor=("valor", "sum"),
    ).sort_values("valor", ascending=False).reset_index(drop=True)
