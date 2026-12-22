"""Métricas de desempenho por SKU e bandeira, no ano móvel.

Só contam meses FECHADOS e só a partir do início da avaliação de cada SKU (3 meses depois da
primeira venda). A média mensal usa só os meses em que o produto vendeu: uma ruptura do
fornecedor não pode transformar um bom item em um item fraco.
"""

import pandas as pd

from app.maturity import CHAVE
from app.sales import keep_closed_months

WINDOW_MONTHS = 12  # ano móvel
DESCRITIVAS = [
    "cod_barras", "produto", "departamento", "grupo", "subgrupo", "gerente", "comprador",
]


def _month_index(datas: pd.Series) -> pd.Series:
    return datas.dt.year * 12 + datas.dt.month


def compute_metrics(
    sales: pd.DataFrame,
    maturity: pd.DataFrame,
    as_of: pd.Timestamp,
    window_months: int = WINDOW_MONTHS,
) -> pd.DataFrame:
    """Uma linha por SKU e bandeira com venda, margem e quantidade médias (e medianas) por mês
    vendido.

    Só entram os SKUs que venderam dentro da janela (ou no mês em andamento): quem parou de
    vender há mais tempo já saiu do sortimento e não deve ser comparado com os demais.
    """
    as_of = pd.Timestamp(as_of)
    ultimo_fechado = as_of.year * 12 + as_of.month - 1
    inicio_janela = ultimo_fechado - window_months + 1

    descritivas = [coluna for coluna in DESCRITIVAS if coluna in sales.columns]
    descricao = sales.sort_values("mes_ref").groupby(CHAVE)[descritivas].last().reset_index()

    fechados = keep_closed_months(sales, as_of)
    fechados = fechados.merge(maturity[CHAVE + ["inicio_avaliacao"]], on=CHAVE)
    mes = _month_index(fechados["mes_ref"])
    avaliado = (
        (mes >= inicio_janela) & (fechados["mes_ref"] >= fechados["inicio_avaliacao"])
        & (fechados["qtde"] > 0)
    )
    janela = fechados[avaliado]

    somas = {
        "venda": ("venda", "sum"),
        "qtde": ("qtde", "sum"),
        "margem": ("margem", "sum"),
        "meses_com_venda": ("mes_ref", "nunique"),
        "venda_mediana_mes": ("venda", "median"),
        "qtde_mediana_mes": ("qtde", "median"),
    }
    if "venda_oferta" in janela.columns:  # a base do gestor nem sempre traz a venda em oferta
        somas["venda_oferta"] = ("venda_oferta", "sum")
    agregado = janela.groupby(CHAVE).agg(**somas).reset_index()

    resultado = maturity.merge(descricao, on=CHAVE).merge(agregado, on=CHAVE, how="left")
    resultado[["venda", "qtde", "margem", "meses_com_venda"]] = resultado[
        ["venda", "qtde", "margem", "meses_com_venda"]
    ].fillna(0)
    resultado[["venda_mediana_mes", "qtde_mediana_mes"]] = resultado[
        ["venda_mediana_mes", "qtde_mediana_mes"]
    ].fillna(0)

    vendeu_na_janela = resultado["ultima_venda"] >= _first_day(inicio_janela)
    resultado = resultado[vendeu_na_janela].copy()

    meses = resultado["meses_com_venda"].where(resultado["meses_com_venda"] > 0)
    resultado["venda_media_mes"] = (resultado["venda"] / meses).fillna(0)
    resultado["qtde_media_mes"] = (resultado["qtde"] / meses).fillna(0)
    resultado["margem_cash_media_mes"] = (resultado["margem"] / meses).fillna(0)
    resultado["margem_pct"] = resultado["margem"] / resultado["venda"].where(resultado["venda"] > 0)
    resultado["pmv"] = resultado["venda"] / resultado["qtde"].where(resultado["qtde"] > 0)
    # % da venda em oferta no ano móvel: venda em oferta / venda (mesmos meses das demais métricas)
    if "venda_oferta" in resultado.columns:
        resultado["pct_venda_oferta"] = (
            resultado["venda_oferta"] / resultado["venda"].where(resultado["venda"] > 0)
        )
    else:
        resultado["pct_venda_oferta"] = float("nan")

    inicio_aval = _month_index(resultado["inicio_avaliacao"]).clip(lower=inicio_janela)
    resultado["meses_na_janela"] = (ultimo_fechado - inicio_aval + 1).clip(lower=0)
    return resultado.reset_index(drop=True)


def variacao_anual(vendas_mensais: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Venda do ano móvel (últimos 12 meses fechados) contra os 12 meses anteriores, por SKU.

    `vendas_mensais` tem uma linha por bandeira, produto e mês (só meses fechados). Só contam
    meses com venda líquida. Sem venda no ano anterior (item novo), a variação fica vazia.
    """
    ultimo = pd.Timestamp(as_of).year * 12 + pd.Timestamp(as_of).month - 1
    com_venda = vendas_mensais[vendas_mensais["qtde"] > 0]
    mes = _month_index(com_venda["mes_ref"])
    atual = com_venda[(mes > ultimo - WINDOW_MONTHS) & (mes <= ultimo)]
    anterior = com_venda[(mes > ultimo - 2 * WINDOW_MONTHS) & (mes <= ultimo - WINDOW_MONTHS)]
    resultado = pd.concat(
        [atual.groupby(CHAVE)["venda"].sum().rename("venda_ano_movel"),
         anterior.groupby(CHAVE)["venda"].sum().rename("venda_ano_anterior")], axis=1
    ).fillna(0)
    resultado["var_venda_pct"] = (
        resultado["venda_ano_movel"] / resultado["venda_ano_anterior"].where(
            resultado["venda_ano_anterior"] > 0) - 1
    )
    return resultado.reset_index()


def _first_day(month_index: int) -> pd.Timestamp:
    """Inverso de _month_index: número de mês corrido -> primeiro dia do mês."""
    ano, mes = divmod(month_index - 1, 12)
    return pd.Timestamp(year=ano, month=mes + 1, day=1)
