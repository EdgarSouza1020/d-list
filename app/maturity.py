"""Primeira venda e estado de maturação de cada SKU, por bandeira.

Regra do negócio: o produto precisa de 90 dias para performar (abastecimento das lojas e
conhecimento do cliente). Se a primeira venda foi em jul/25, a avaliação começa em out/25.
Se o produto saiu do mix e voltou depois de um longo intervalo, ele volta a ser novo.
"""

import numpy as np
import pandas as pd

MATURATION_MONTHS = 3  # meses de espera depois da primeira venda
MIN_EVAL_MONTHS = 3  # meses avaliados necessários para considerar o histórico suficiente
# Meses seguidos sem nenhuma venda que indicam que o produto saiu do mix. Intervalos menores
# (como uma ruptura do fornecedor) não zeram a contagem.
REENTRY_GAP_MONTHS = 6

EM_MATURACAO = "em_maturacao"
POUCOS_DADOS = "poucos_dados"
MADURO = "maduro"

CHAVE = ["bandeira", "cod_produto"]


def _month_index(datas: pd.Series) -> pd.Series:
    """Transforma datas em um número de mês corrido, para facilitar a conta de meses."""
    return datas.dt.year * 12 + datas.dt.month


def first_sales(sales: pd.DataFrame, reentry_gap_months: int = REENTRY_GAP_MONTHS) -> pd.DataFrame:
    """Início do ciclo atual de venda de cada SKU em cada bandeira.

    Um novo ciclo começa na primeira venda ou depois de `reentry_gap_months` meses seguidos
    sem vender. Vale o início do ciclo MAIS RECENTE. Meses sem venda ou com devolução
    (qtde <= 0) não contam.
    """
    vendas = (
        sales.loc[sales["qtde"] > 0, CHAVE + ["mes_ref"]]
        .drop_duplicates()
        .sort_values(CHAVE + ["mes_ref"])
    )
    mes = _month_index(vendas["mes_ref"])
    anterior = mes.groupby([vendas["bandeira"], vendas["cod_produto"]]).shift()
    vendas["inicia_ciclo"] = anterior.isna() | ((mes - anterior - 1) >= reentry_gap_months)

    resultado = vendas.groupby(CHAVE).agg(
        primeira_venda_historica=("mes_ref", "min"),
        ultima_venda=("mes_ref", "max"),
    )
    resultado["primeira_venda"] = vendas[vendas["inicia_ciclo"]].groupby(CHAVE)["mes_ref"].max()
    resultado["reentrada"] = resultado["primeira_venda"] > resultado["primeira_venda_historica"]
    return resultado.reset_index()


def classify_maturity(
    sales: pd.DataFrame,
    as_of: pd.Timestamp,
    history_start: pd.Timestamp | None = None,
    maturation_months: int = MATURATION_MONTHS,
    min_eval_months: int = MIN_EVAL_MONTHS,
    reentry_gap_months: int = REENTRY_GAP_MONTHS,
) -> pd.DataFrame:
    """Classifica cada SKU por bandeira em: em_maturacao, poucos_dados ou maduro.

    - Só meses FECHADOS contam: o mês de `as_of` está em andamento e fica de fora.
    - A avaliação começa `maturation_months` depois da primeira venda do ciclo atual.
    - Se o ciclo começa no primeiro mês da base (e não é uma reentrada), não dá para saber
      quando o produto realmente começou a vender. Ele é tratado como maduro e marcado como
      não confiável.
    """
    as_of = pd.Timestamp(as_of)
    history_start = sales["mes_ref"].min() if history_start is None else pd.Timestamp(history_start)

    resultado = first_sales(sales, reentry_gap_months)
    inicio = _month_index(resultado["primeira_venda"]) + maturation_months
    ultimo_fechado = as_of.year * 12 + as_of.month - 1

    resultado["inicio_avaliacao"] = resultado["primeira_venda"] + pd.DateOffset(
        months=maturation_months
    )
    resultado["meses_avaliados"] = (ultimo_fechado - inicio + 1).clip(lower=0)
    resultado["primeira_venda_confiavel"] = resultado["primeira_venda"] > history_start

    resultado["estado"] = np.select(
        [
            ~resultado["primeira_venda_confiavel"],
            resultado["meses_avaliados"] == 0,
            resultado["meses_avaliados"] < min_eval_months,
        ],
        [MADURO, EM_MATURACAO, POUCOS_DADOS],
        default=MADURO,
    )
    return resultado
