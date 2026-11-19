"""As tabelas de um item: o ranking do subgrupo (nosso), o ranking da categoria no mercado e as
vendas mês a mês. É o que a tela mostra no detalhe de cada item sugerido."""

import numpy as np
import pandas as pd

from app.classify import decil

NAO_COMPARA = ("em_maturacao", "sem_comparaveis")


def indice_de_preco(nosso: pd.Series, mercado: pd.Series) -> pd.Series:
    """Price Index = nosso preço médio / preço médio do mercado x 100 (100 = igual)."""
    return nosso / mercado.where(mercado > 0) * 100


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
    t["price_index"] = indice_de_preco(t["pmv"], t["mercado_preco_medio"])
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


def tabela_meses(
    series: pd.DataFrame, sku: pd.Series, mes_referencia: pd.Timestamp, ultimos: int | None = None
) -> pd.DataFrame:
    """Vendas do item mês a mês, sem pular meses (o mês sem venda aparece com zero).

    Sem `ultimos`, traz todo o histórico: do primeiro mês com registro até `mes_referencia`
    (o último mês fechado). Com `ultimos=12`, sempre os 12 últimos meses (o ano móvel).
    """
    doitem = series[
        (series["bandeira"] == sku["bandeira"]) & (series["cod_produto"] == sku["cod_produto"])
    ].set_index("mes_ref")
    fim = pd.Timestamp(mes_referencia)
    if ultimos:
        calendario = pd.date_range(end=fim, periods=ultimos, freq="MS")
    elif doitem.empty:
        calendario = pd.DatetimeIndex([])
    else:
        calendario = pd.date_range(start=doitem.index.min(), end=fim, freq="MS")
    t = doitem[["venda", "qtde", "margem"]].reindex(calendario).fillna(0.0)
    t["margem_pct"] = t["margem"] / t["venda"].where(t["venda"] > 0)
    t["pmv"] = t["venda"] / t["qtde"].where(t["qtde"] > 0)
    t.index.name = "mes_ref"
    return t.reset_index()
