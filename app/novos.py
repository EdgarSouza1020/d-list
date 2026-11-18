"""Acompanhamento dos itens novos e das entradas e saídas do sortimento.

Três coisas, todas calculadas a partir das vendas (sem cadastro):

- `situacao_novos`: o que aconteceu com os itens que começaram a vender nos últimos 6 meses
  (em maturação, em avaliação, bons ou sugeridos para a D-LIST);
- `alertas_maturacao`: item que ainda não pode ser julgado, mas já vende abaixo do esperado.
  É um alerta, nunca uma sugestão de D-LIST;
- `base_mensal`: por mês, quantos SKUs entraram e saíram e quanto isso pesou no faturamento,
  com os atributos para quebrar por departamento, subgrupo, comprador e gerente.

A "data de entrada" do item é a da primeira venda do ciclo atual (a base não traz a data de
cadastro). Reentrada no mix (6 meses sem vender) conta como entrada nova.
"""

import numpy as np
import pandas as pd

from app.maturity import CHAVE, EM_MATURACAO, MADURO, POUCOS_DADOS, first_sales
from app.sales import SEM_INFORMACAO, keep_closed_months

JANELA_NOVOS_MESES = 6  # "novo" = começou a vender nos últimos 6 meses
MESES_SEM_VENDA_SAIDA = 3  # sem vender há 3 meses fechados: o item saiu do sortimento
MIN_MESES_ALERTA = 2  # meses de venda (depois do 1º, parcial) para avaliar o ritmo
MIN_COMPARAVEIS = 3  # itens maduros no subgrupo para ter com quem comparar
PIOR_FRACAO = 0.25  # mesmo corte da prioridade alta: pior quartil

SUBGRUPO = ["bandeira", "grupo", "subgrupo"]
ATRIBUTOS = ["departamento", "grupo", "subgrupo", "comprador", "gerente"]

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
    julgados (em maturação ou com poucos meses).

    O item entra em alerta se, desde que começou a vender, está no pior quartil do subgrupo
    em unidades por mês E em margem % (a mesma régua da prioridade alta), comparado com os
    itens maduros do subgrupo. Exige pelo menos `MIN_MESES_ALERTA` meses de venda e
    `MIN_COMPARAVEIS` itens maduros para comparar.
    """
    df = classificacao.copy()
    ainda_nao_julgado = df["estado"].isin([EM_MATURACAO, POUCOS_DADOS])
    ritmo = _ritmo_dos_novos(serie, df.loc[ainda_nao_julgado, CHAVE + ["primeira_venda"]])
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
        ainda_nao_julgado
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


def resumo_novos(classificacao: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Os números do funil dos itens novos, por bandeira e para a rede toda (Total).

    SKUs contam uma vez por bandeira; no Total, o mesmo código vendido nas duas bandeiras
    conta uma vez só.
    """
    linhas = []
    for bandeira, dados in [("Total", classificacao)] + list(classificacao.groupby("bandeira")):
        novos = dados[dados["novo_6m"]]
        linha = {
            "mes": _inicio_mes(as_of) - pd.DateOffset(months=1),
            "bandeira": bandeira,
            "sortimento": dados["cod_produto"].nunique(),
            "novos_6m": novos["cod_produto"].nunique(),
            "alertas": novos.loc[novos["alerta_maturacao"], "cod_produto"].nunique(),
        }
        for situacao in ORDEM_SITUACOES:
            linha[situacao] = novos.loc[novos["situacao_novo"] == situacao, "cod_produto"].nunique()
        linhas.append(linha)
    return pd.DataFrame(linhas)


def _atributos_por_sku(sales: pd.DataFrame) -> pd.DataFrame:
    colunas = [c for c in ATRIBUTOS if c in sales.columns]
    atributos = sales.sort_values("mes_ref").groupby(CHAVE)[colunas].last().reset_index()
    for coluna in ATRIBUTOS:
        if coluna not in atributos:
            atributos[coluna] = SEM_INFORMACAO
    return atributos


def _venda_perdida(mensal: pd.DataFrame, saidas: pd.DataFrame) -> pd.Series:
    """Venda mensal média nos 12 meses até a última venda de cada item que saiu."""
    dados = mensal.merge(saidas[CHAVE + ["ultima_venda", "primeira_venda_historica"]], on=CHAVE)
    inicio = dados["ultima_venda"] - pd.DateOffset(months=11)
    dados = dados[(dados["mes_ref"] <= dados["ultima_venda"]) & (dados["mes_ref"] >= inicio)]
    total = dados.groupby(CHAVE)["venda"].sum()
    meses_vida = (
        (saidas["ultima_venda"].dt.year - saidas["primeira_venda_historica"].dt.year) * 12
        + saidas["ultima_venda"].dt.month - saidas["primeira_venda_historica"].dt.month + 1
    ).clip(upper=12)
    meses_vida.index = pd.MultiIndex.from_frame(saidas[CHAVE])
    return (total / meses_vida).reindex(meses_vida.index).fillna(0)


def base_mensal(  # pylint: disable=too-many-locals
    sales: pd.DataFrame, as_of: pd.Timestamp
) -> pd.DataFrame:
    """Uma linha por mês e combinação de atributos (bandeira, departamento, grupo, subgrupo,
    comprador, gerente) com:

    - `entraram`: SKUs que começaram a vender no mês;
    - `sairam`: SKUs cujo último mês de venda foi o anterior e que seguem sem vender há
      `MESES_SEM_VENDA_SAIDA` meses fechados;
    - `venda_novos`: venda do mês dos SKUs que entraram nos últimos 6 meses;
    - `venda_perdida`: venda mensal que os SKUs que saíram faziam (média dos 12 meses até a
      saída). Conta no mês da saída;
    - `venda_total`: venda do mês.

    Use as vendas SEM o filtro de "ativo em loja": o item que saiu já está bloqueado e não
    aparece nesse filtro.
    """
    fechados = keep_closed_months(sales, as_of)
    mensal = fechados.groupby(CHAVE + ["mes_ref"], as_index=False)[["venda", "qtde"]].sum()
    ciclos = first_sales(fechados)
    ultimo_fechado = _inicio_mes(as_of) - pd.DateOffset(months=1)
    historico_inicio = fechados["mes_ref"].min()
    atributos = _atributos_por_sku(fechados)
    chave_atributos = ["bandeira", *ATRIBUTOS]

    # Venda de cada mês, e a parte que veio de itens novos
    base = mensal.merge(ciclos[CHAVE + ["primeira_venda"]], on=CHAVE)
    confiavel = base["primeira_venda"] > historico_inicio
    fim_novo = base["primeira_venda"] + pd.DateOffset(months=JANELA_NOVOS_MESES)
    novo = confiavel & (base["mes_ref"] >= base["primeira_venda"]) & (base["mes_ref"] < fim_novo)
    eventos = [
        pd.DataFrame(
            {
                **{c: base[c] for c in CHAVE},
                "mes": base["mes_ref"],
                "venda_total": base["venda"],
                "venda_novos": base["venda"].where(novo, 0.0),
            }
        )
    ]

    entradas = ciclos[ciclos["primeira_venda"] > historico_inicio]
    eventos.append(
        pd.DataFrame({**{c: entradas[c] for c in CHAVE}, "mes": entradas["primeira_venda"],
                      "entraram": 1})
    )

    limite = ultimo_fechado - pd.DateOffset(months=MESES_SEM_VENDA_SAIDA - 1)
    saidas = ciclos[ciclos["ultima_venda"] < limite].reset_index(drop=True)
    if not saidas.empty:
        perdida = _venda_perdida(mensal, saidas)
        eventos.append(
            pd.DataFrame(
                {
                    **{c: saidas[c] for c in CHAVE},
                    "mes": saidas["ultima_venda"] + pd.DateOffset(months=1),
                    "sairam": 1,
                    "venda_perdida": perdida.to_numpy(),
                }
            )
        )

    tudo = pd.concat(eventos, ignore_index=True).fillna(0)
    tudo = tudo.merge(atributos, on=CHAVE, how="left")
    medidas = ["venda_total", "venda_novos", "entraram", "sairam", "venda_perdida"]
    for medida in medidas:
        if medida not in tudo:
            tudo[medida] = 0.0
    resultado = tudo.groupby(["mes", *chave_atributos], as_index=False)[medidas].sum()
    return resultado[resultado["mes"] <= ultimo_fechado].reset_index(drop=True)


def mes_saidas_confirmadas(mes: pd.Timestamp) -> pd.Timestamp:
    """Último mês com saídas já confirmadas. O item só é dado como saído depois de
    `MESES_SEM_VENDA_SAIDA` meses fechados sem vender, então as saídas dos meses mais
    recentes ainda não existem."""
    return pd.Timestamp(mes) - pd.DateOffset(months=MESES_SEM_VENDA_SAIDA)


def quebra(base: pd.DataFrame, mes: pd.Timestamp, por: str | None = None) -> pd.DataFrame:
    """Entradas e venda dos novos no `mes`, e saídas e venda perdida no último mês com saída
    confirmada, na rede toda ou quebradas por `por` (departamento, comprador...)."""
    entradas = acompanhamento(base, mes, por)
    saidas = acompanhamento(base, mes_saidas_confirmadas(mes), por)
    chave = entradas.columns[0]
    saidas = saidas[[chave, "sairam", "venda_perdida"]]
    resultado = entradas.drop(columns=["sairam", "venda_perdida"]).merge(
        saidas, on=chave, how="outer"
    ).fillna(0)
    return resultado.sort_values("venda_total", ascending=False).reset_index(drop=True)


def acompanhamento(
    base: pd.DataFrame, mes: pd.Timestamp, por: str | None = None
) -> pd.DataFrame:
    """Os números do mês (e o % do faturamento que os itens novos representam), na rede toda
    ou quebrados por um atributo (`bandeira`, `departamento`, `subgrupo`, `comprador`...)."""
    dados = base[base["mes"] == pd.Timestamp(mes)]
    if por is None:
        dados = dados.assign(total="Total")
        por = "total"
    soma = dados.groupby(por, as_index=False)[
        ["entraram", "sairam", "venda_novos", "venda_perdida", "venda_total"]
    ].sum()
    soma["pct_venda_novos"] = soma["venda_novos"] / soma["venda_total"].where(
        soma["venda_total"] > 0
    )
    return soma.sort_values("venda_total", ascending=False).reset_index(drop=True)
