"""Uso do estoque diário: o que ainda está no sortimento de cada bandeira e quanto está parado."""

from pathlib import Path

import pandas as pd

from app import config

ATIVO = "Ativo"


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Padroniza os nomes das colunas: '%IdProduto' vira 'idproduto', 'Status Estoque' vira
    'status_estoque'."""
    df = df.copy()
    df.columns = [col.lstrip("%").strip().lower().replace(" ", "_") for col in df.columns]
    return df


def read_stock(caminho: Path = config.ESTOQUE_PATH) -> pd.DataFrame:
    """Lê o estoque do dia (parquet do gestor), padroniza as colunas e mantém só as lojas do
    grupo. A data vem como número do Excel (ex.: 46338) e vira data."""
    df = normalize_columns(pd.read_parquet(caminho))
    df["data"] = pd.to_datetime("1899-12-30") + pd.to_timedelta(df["data"], unit="D")
    return df[df["idunidade"].isin(config.LOJAS_GRUPO)].reset_index(drop=True)


def _com_bandeira(stock: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta a bandeira de cada loja e padroniza o código do produto como texto."""
    df = stock.copy()
    df["bandeira"] = df["idunidade"].map(config.BANDEIRA_DA_LOJA)
    df["cod_produto"] = df["idproduto"].astype(str)
    return df[df["bandeira"].notna()]


def keep_active_products(sales: pd.DataFrame, stock: pd.DataFrame) -> pd.DataFrame:
    """Mantém só os produtos ativos em pelo menos uma loja DA PRÓPRIA BANDEIRA.

    D-LIST é bloquear: quem já está bloqueado em todas as lojas da bandeira saiu do sortimento
    (mesmo que sobre uma unidade no estoque). Quem não aparece no estoque também sai.
    """
    df = _com_bandeira(stock)
    ativos = df.loc[df["status"].str.strip().eq(ATIVO), ["bandeira", "cod_produto"]]
    ativos = ativos.drop_duplicates()
    mantidos = sales.merge(ativos, on=["bandeira", "cod_produto"], how="inner")
    return mantidos.reset_index(drop=True)


def stock_summary(stock: pd.DataFrame) -> pd.DataFrame:
    """Por bandeira e produto: lojas ativas, lojas ativas sem estoque (as que já podem ser
    bloqueadas), unidades em estoque, lojas com estoque e valor parado (estoque x custo)."""
    df = _com_bandeira(stock)
    chave = ["bandeira", "cod_produto"]
    ativas = (
        df[df["status"].str.strip().eq(ATIVO)].groupby(chave)["idunidade"].nunique()
        .rename("lojas_ativas")
    )
    ativas_sem_estoque = (
        df[df["status"].str.strip().eq(ATIVO) & (df["estoque"] <= 0)].groupby(chave)["idunidade"]
        .nunique().rename("lojas_ativas_sem_estoque")
    )
    com_estoque = df[df["estoque"] > 0].copy()
    com_estoque["valor_estoque"] = com_estoque["estoque"] * com_estoque["custo_estoque"]
    parado = com_estoque.groupby(chave).agg(
        estoque_total=("estoque", "sum"),
        lojas_com_estoque=("idunidade", "nunique"),
        valor_estoque=("valor_estoque", "sum"),
    )
    return pd.concat([ativas, ativas_sem_estoque, parado], axis=1).fillna(0).reset_index()
