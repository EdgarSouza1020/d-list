"""Uso do estoque diário: o que ainda está no sortimento de cada bandeira e quanto está parado."""

from pathlib import Path

import pandas as pd

from app import config

ATIVO = "Ativo"


def latest_stock(history_dir: Path = config.HISTORY_DIR) -> pd.DataFrame:
    """Foto de estoque mais recente guardada no histórico."""
    arquivos = sorted((history_dir / "estoque").glob("*.parquet"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhuma foto de estoque em {history_dir / 'estoque'}")
    return pd.read_parquet(arquivos[-1])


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
    """Por bandeira e produto: lojas ativas, unidades em estoque, lojas com estoque e valor
    parado (estoque x custo unitário)."""
    df = _com_bandeira(stock)
    chave = ["bandeira", "cod_produto"]
    ativas = (
        df[df["status"].str.strip().eq(ATIVO)].groupby(chave)["idunidade"].nunique()
        .rename("lojas_ativas")
    )
    com_estoque = df[df["estoque"] > 0].copy()
    com_estoque["valor_estoque"] = com_estoque["estoque"] * com_estoque["custo_estoque"]
    parado = com_estoque.groupby(chave).agg(
        estoque_total=("estoque", "sum"),
        lojas_com_estoque=("idunidade", "nunique"),
        valor_estoque=("valor_estoque", "sum"),
    )
    return pd.concat([ativas, parado], axis=1).fillna(0).reset_index()
