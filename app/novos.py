"""Itens novos: a situação de cada um e o alerta de maturação (calculados a partir das vendas).

- `marcar_novos`: o que aconteceu com os itens que começaram a vender nos últimos 6 meses
  (em maturação, em avaliação, bons ou sugeridos para a D-LIST);
- `marcar_alertas`: item que ainda não pode ser analisado, mas já vende abaixo do esperado.
  É um alerta, nunca uma sugestão de D-LIST.

A "data de entrada" do item é a da primeira venda do ciclo atual (a base não traz a data de
cadastro). Reentrada no mix (6 meses sem vender) conta como entrada nova.
"""

import numpy as np
import pandas as pd

from app.maturity import CHAVE, EM_MATURACAO, MADURO, POUCOS_DADOS

JANELA_NOVOS_MESES = 6  # "novo" = começou a vender nos últimos 6 meses
MIN_MESES_ALERTA = 2  # meses de venda (depois do 1º, parcial) para avaliar o ritmo
MIN_COMPARAVEIS = 3  # itens maduros no subgrupo para ter com quem comparar
PIOR_FRACAO = 0.25  # mesmo corte da prioridade alta: pior quartil

SUBGRUPO = ["bandeira", "grupo", "subgrupo"]

EM_MATURACAO_SIT = "Em maturação"
EM_AVALIACAO_SIT = "Em avaliação (poucos meses)"
BOA_SIT = "Boa performance"
D_LIST_SIT = "Sugestão de D-LIST"
ORDEM_SITUACOES = [EM_MATURACAO_SIT, EM_AVALIACAO_SIT, BOA_SIT, D_LIST_SIT]


def _inicio_mes(data: pd.Timestamp) -> pd.Timestamp:
    return pd.Timestamp(data).normalize().replace(day=1)


def marcar_novos(classificacao: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Acrescenta `novo_6m` (começou a vender nos últimos 6 meses) e `situacao_novo`."""
    df = classificacao.copy()
    corte = _inicio_mes(as_of) - pd.DateOffset(months=JANELA_NOVOS_MESES)
    df["novo_6m"] = (df["primeira_venda"] >= corte) & df["primeira_venda_confiavel"]
    situacao = np.select(
        [
            df["estado"] == EM_MATURACAO,
            df["estado"] == POUCOS_DADOS,
            df["sugerido_dlist"],
        ],
        [EM_MATURACAO_SIT, EM_AVALIACAO_SIT, D_LIST_SIT],
        default=BOA_SIT,
    )
    df["situacao_novo"] = np.where(df["novo_6m"], situacao, "")
    return df


def _ritmo_dos_novos(serie: pd.DataFrame, primeira_venda: pd.DataFrame) -> pd.DataFrame:
    """Unidades por mês e margem % de cada item desde a primeira venda, sem o 1º mês (parcial).
    `serie` já traz só meses fechados."""
    dados = serie.merge(primeira_venda[CHAVE + ["primeira_venda"]], on=CHAVE)
    dados = dados[(dados["mes_ref"] > dados["primeira_venda"]) & (dados["qtde"] > 0)]
    ritmo = dados.groupby(CHAVE).agg(
        ritmo_meses=("mes_ref", "nunique"),
        _qtde=("qtde", "sum"),
        _venda=("venda", "sum"),
        _margem=("margem", "sum"),
    )
    ritmo["ritmo_qtde_mes"] = ritmo["_qtde"] / ritmo["ritmo_meses"]
    ritmo["ritmo_margem_pct"] = ritmo["_margem"] / ritmo["_venda"].where(ritmo["_venda"] > 0)
    return ritmo[["ritmo_meses", "ritmo_qtde_mes", "ritmo_margem_pct"]].reset_index()


def marcar_alertas(classificacao: pd.DataFrame, serie: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta `alerta_maturacao` e `alerta_motivo` aos itens que ainda não podem ser
    analisados (em maturação ou com poucos meses).

    O item entra em alerta se, desde que começou a vender, está no pior quartil do subgrupo
    em unidades por mês E em margem % (a mesma régua da prioridade alta), comparado com os
    itens maduros do subgrupo. Exige pelo menos `MIN_MESES_ALERTA` meses de venda e
    `MIN_COMPARAVEIS` itens maduros para comparar.
    """
    df = classificacao.copy()
    ainda_nao_analisado = df["estado"].isin([EM_MATURACAO, POUCOS_DADOS])
    ritmo = _ritmo_dos_novos(serie, df.loc[ainda_nao_analisado, CHAVE + ["primeira_venda"]])
    df = df.merge(ritmo, on=CHAVE, how="left")

    maduros = df[df["estado"] == MADURO].groupby(SUBGRUPO)
    referencia = pd.DataFrame(
        {
            "ref_qtde_p25": maduros["qtde_media_mes"].quantile(PIOR_FRACAO),
            "ref_margem_p25": maduros["margem_pct"].quantile(PIOR_FRACAO),
            "ref_itens": maduros["cod_produto"].size(),
        }
    ).reset_index()
    df = df.merge(referencia, on=SUBGRUPO, how="left")

    qtde_baixa = df["ritmo_qtde_mes"] <= df["ref_qtde_p25"]
    margem_baixa = df["ritmo_margem_pct"].isna() | (df["ritmo_margem_pct"] <= df["ref_margem_p25"])
    df["alerta_maturacao"] = (
        ainda_nao_analisado
        & (df["ritmo_meses"] >= MIN_MESES_ALERTA)
        & (df["ref_itens"] >= MIN_COMPARAVEIS)
        & qtde_baixa
        & margem_baixa
    )
    df["alerta_motivo"] = np.where(
        df["alerta_maturacao"],
        "Ainda em fase de avaliação, mas vende "
        + df["ritmo_qtde_mes"].round(1).astype(str)
        + " un./mês e tem margem de "
        + (df["ritmo_margem_pct"] * 100).round(1).astype(str)
        + "%: no pior quartil do subgrupo",
        "",
    )
    return df.drop(columns=["ref_qtde_p25", "ref_margem_p25", "ref_itens"])
