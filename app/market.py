"""Base de mercado (Nielsen): ranking dos itens dentro da categoria e sugestões de cadastro.

Os canais do mercado são comparados com as nossas bandeiras:
L4L AS Int SC (varejo) -> Rede Top | L4L C&C Int SC (atacado) -> Preceiro.
"""

import pandas as pd

from app.curves import abc_classes
from app.sales import MIN_BARCODE_LEN, barcode_key, slugify

CANAIS = {"L4L AS Int SC": "Rede Top", "L4L C&C Int SC": "Preceiro"}

RENAME = {
    "markets": "bandeira",
    "periods": "periodo",
    "categorias_scantrack": "categoria",
    "barcode": "cod_barras",
    "vendas_valor": "valor",
    "vendas_valor_ano_ant": "valor_ano_ant",
    "vendas_unidades": "unidades",
    "vendas_unidades_ano_ant": "unidades_ano_ant",
    "preco_medio_unidades": "preco_medio",
    "importancia_vendas_valor_qualquer_promo": "pct_oferta",
}

CHAVE = ["bandeira", "categoria"]


def normalize_market(df: pd.DataFrame) -> pd.DataFrame:
    """Padroniza colunas, troca o canal pela bandeira e normaliza o código de barras."""
    df = df.copy()
    df.columns = [RENAME.get(slug, slug) for slug in map(slugify, df.columns)]

    desconhecidos = set(df["bandeira"]) - set(CANAIS)
    if desconhecidos:
        raise ValueError(f"Canal desconhecido: {sorted(desconhecidos)}")
    df["bandeira"] = df["bandeira"].map(CANAIS)
    df["cod_barras"] = barcode_key(df["cod_barras"])
    df[["valor", "unidades"]] = df[["valor", "unidades"]].fillna(0)
    # % da venda em valor que foi em promoção (o Nielsen manda de 0 a 100); exportações antigas
    # não têm a coluna
    df["pct_oferta"] = (df["pct_oferta"] / 100) if "pct_oferta" in df.columns else float("nan")
    if "periodo" not in df.columns:
        df["periodo"] = pd.NA
    return df


def _sum_or_nan(serie: pd.Series) -> float:
    """Soma, mas devolve vazio (e não 0) quando todos os valores são vazios. Assim 'sem
    venda no ano anterior' continua diferente de 'vendeu zero'."""
    return serie.sum(min_count=1)


def dedupe_market(df: pd.DataFrame) -> pd.DataFrame:
    """Um código de barras pode vir em várias linhas (variações de descrição). Soma os
    valores e fica com a categoria e a descrição da linha que mais vendeu."""
    if "periodo" not in df.columns:
        df = df.assign(periodo=pd.NA)
    df = df.sort_values("valor", ascending=False)
    if "pct_oferta" not in df.columns:
        df = df.assign(pct_oferta=float("nan"))
    df = df.assign(valor_oferta=df["pct_oferta"] * df["valor"])
    agrupado = df.groupby(["bandeira", "cod_barras"], as_index=False).agg(
        categoria=("categoria", "first"),
        item=("item", "first"),
        periodo=("periodo", "first"),
        valor=("valor", "sum"),
        unidades=("unidades", "sum"),
        valor_ano_ant=("valor_ano_ant", _sum_or_nan),
        unidades_ano_ant=("unidades_ano_ant", _sum_or_nan),
        valor_oferta=("valor_oferta", _sum_or_nan),
    )
    # % em oferta: média das linhas do mesmo código, ponderada pelo valor vendido
    agrupado["pct_oferta"] = agrupado.pop("valor_oferta") / agrupado["valor"].where(
        agrupado["valor"] > 0)
    # Preço médio recalculado depois de somar as linhas do mesmo código
    unidades = agrupado["unidades"].where(agrupado["unidades"] > 0)
    agrupado["preco_medio"] = agrupado["valor"] / unidades
    return agrupado


def rank_in_category(market: pd.DataFrame) -> pd.DataFrame:
    """Para cada item: ranking, participação, curva ABC e quartil dentro da categoria."""
    df = market.sort_values(CHAVE + ["valor"], ascending=[True, True, False]).copy()
    grupo = df.groupby(CHAVE)["valor"]

    total = grupo.transform("sum")

    df["itens_categoria"] = grupo.transform("size")
    df["valor_categoria"] = total
    df["ranking"] = grupo.rank(method="first", ascending=False).astype(int)
    df["participacao"] = (df["valor"] / total.where(total > 0)).fillna(0)
    df["curva"] = abc_classes(df, CHAVE, "valor")
    df["quartil"] = (df["ranking"] - 1) * 4 // df["itens_categoria"] + 1
    df["crescimento"] = (df["valor"] / df["valor_ano_ant"].where(df["valor_ano_ant"] > 0)) - 1
    df["novo_no_mercado"] = df["valor_ano_ant"].isna() & (df["valor"] > 0)
    return df.reset_index(drop=True)


def attach_market_context(candidates: pd.DataFrame, ranked: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta aos candidatos (colunas bandeira e cod_barras) a posição de cada um no
    mercado. Quem não aparece no mercado fica com as colunas vazias."""
    contexto = ranked.drop(columns=["item"]).add_prefix("mercado_")
    contexto = contexto.rename(columns={"mercado_bandeira": "bandeira",
                                        "mercado_cod_barras": "cod_barras"})
    return candidates.merge(contexto, on=["bandeira", "cod_barras"], how="left")


def suggest_additions(
    ranked: pd.DataFrame,
    carried_barcodes: set[str],
    bandeira: str,
    categoria: str,
    top_n: int = 5,
) -> pd.DataFrame:
    """Itens que mais vendem na categoria do mercado e que NÃO temos (só com código real)."""
    na_categoria = (ranked["bandeira"] == bandeira) & (ranked["categoria"] == categoria)
    tem_codigo = ranked["cod_barras"].str.len() >= MIN_BARCODE_LEN
    nao_temos = ~ranked["cod_barras"].isin(carried_barcodes)
    return ranked[na_categoria & tem_codigo & nao_temos].sort_values("ranking").head(top_n)


PERFORMANCE_MERCADO = {
    "A": "Boa performance no mercado",
    "B": "Performance razoável no mercado",
    "C": "Baixa performance no mercado",
}
SEM_DADO_MERCADO = "Sem dado de mercado"


def market_performance(classified: pd.DataFrame) -> pd.DataFrame:
    """Camada 3: como o item vai no mercado (coluna `performance_mercado`), pela curva ABC dele
    na categoria (faturamento): A = boa, B = razoável, C = baixa. Sem a curva (o código de barras
    não aparece no mercado), é "sem dado"."""
    df = classified.copy()
    df["performance_mercado"] = (
        df["mercado_curva"].map(PERFORMANCE_MERCADO).fillna(SEM_DADO_MERCADO)
    )
    return df
