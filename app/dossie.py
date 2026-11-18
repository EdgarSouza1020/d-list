"""As tabelas de um item: o ranking do subgrupo (nosso), o ranking da categoria no mercado e as
vendas mês a mês. É o que a tela mostra no detalhe de cada item sugerido."""

import numpy as np
import pandas as pd

DECIS = 10
NAO_COMPARA = ("em_maturacao", "poucos_dados", "sem_comparaveis")


def decil(posicao: pd.Series, total: int) -> pd.Series:
    """Decil de 1 (melhores) a 10 (piores) a partir da posição (1 = o que mais vende).

    Com menos de 10 itens alguns decis ficam vazios: é normal.
    """
    return np.ceil(posicao * DECIS / total).astype(int)


def tabela_subgrupo(result: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    """Todos os itens comparáveis do subgrupo do `sku`, do que mais vende ao que menos vende.

    A posição e o decil seguem a venda média por mês (a mesma do quadrante). As medianas são
    para referência. `price_index` = nosso preço médio / preço médio do mercado (100 = igual).
    """
    mesmo = (
        (result["bandeira"] == sku["bandeira"])
        & (result["grupo"] == sku["grupo"])
        & (result["subgrupo"] == sku["subgrupo"])
        & ~result["quadrante"].isin(NAO_COMPARA)
    )
    t = result[mesmo].sort_values("venda_media_mes", ascending=False).copy()
    t["posicao"] = t["venda_media_mes"].rank(method="min", ascending=False).astype(int)
    t["decil"] = decil(t["posicao"], len(t))
    mercado = t["mercado_preco_medio"].where(t["mercado_preco_medio"] > 0)
    t["price_index"] = t["pmv"] / mercado * 100
    t["e_este"] = t["cod_produto"] == sku["cod_produto"]
    return t.reset_index(drop=True)


def tabela_mercado(market: pd.DataFrame, result: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    """Todos os itens da categoria do `sku` no mercado (mesmo canal), do que mais vende ao que
    menos vende, indicando quais estão no nosso mix."""
    na_categoria = (market["bandeira"] == sku["bandeira"]) & (
        market["categoria"] == sku["mercado_categoria"]
    )
    t = market[na_categoria].sort_values("ranking").copy()
    t["decil"] = decil(t["ranking"], len(t))
    nossos = result[result["bandeira"] == sku["bandeira"]].drop_duplicates("cod_barras")
    subgrupo = nossos.set_index(nossos["cod_barras"].astype(str))["subgrupo"]
    t["subgrupo_nosso"] = t["cod_barras"].astype(str).map(subgrupo).fillna("")
    t["mix"] = np.where(t["subgrupo_nosso"] != "", "sim", "não")
    t["e_este"] = t["cod_barras"].astype(str) == str(sku["cod_barras"])
    return t.reset_index(drop=True)


def tabela_meses(series: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    """Vendas mês a mês do item (todos os meses fechados da base)."""
    t = series[
        (series["bandeira"] == sku["bandeira"]) & (series["cod_produto"] == sku["cod_produto"])
    ].sort_values("mes_ref").copy()
    t["margem_pct"] = t["margem"] / t["venda"].where(t["venda"] > 0)
    t["pmv"] = t["venda"] / t["qtde"].where(t["qtde"] > 0)
    return t.reset_index(drop=True)
