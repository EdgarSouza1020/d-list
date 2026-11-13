"""Uso do estoque diario para limpar o que ja saiu do sortimento."""

from pathlib import Path

import pandas as pd

from app import config

BLOQUEADO_SEM_ESTOQUE = "Bloqueado Sem Estoque"


def latest_stock(history_dir: Path = config.HISTORY_DIR) -> pd.DataFrame:
    """Foto de estoque mais recente guardada no historico."""
    arquivos = sorted((history_dir / "estoque").glob("*.parquet"))
    if not arquivos:
        raise FileNotFoundError(f"Nenhuma foto de estoque em {history_dir / 'estoque'}")
    return pd.read_parquet(arquivos[-1])


def dead_products(stock: pd.DataFrame) -> set[str]:
    """Produtos que ja morreram: bloqueados e sem estoque em TODAS as lojas em que existem.
    Se em alguma loja ainda esta ativo ou tem estoque, nao entra."""
    morto = stock["status_estoque"].str.strip().eq(BLOQUEADO_SEM_ESTOQUE)
    return set(morto.groupby(stock["idproduto"].astype(str)).all().loc[lambda x: x].index)


def drop_dead_products(sales: pd.DataFrame, stock: pd.DataFrame) -> pd.DataFrame:
    """Remove das vendas os produtos bloqueados e sem estoque. Quem nao aparece no estoque
    fica (sem informacao nao se descarta)."""
    return sales[~sales["cod_produto"].isin(dead_products(stock))].reset_index(drop=True)


def stock_summary(stock: pd.DataFrame) -> pd.DataFrame:
    """Estoque atual por produto: unidades, lojas com estoque e valor parado (estoque x custo)."""
    com_estoque = stock[stock["estoque"] > 0].copy()
    com_estoque["valor_estoque"] = com_estoque["estoque"] * com_estoque["custo_estoque"]
    resumo = com_estoque.groupby(com_estoque["idproduto"].astype(str)).agg(
        estoque_total=("estoque", "sum"),
        lojas_com_estoque=("idunidade", "nunique"),
        valor_estoque=("valor_estoque", "sum"),
    )
    resumo.index.name = "cod_produto"
    return resumo.reset_index()
