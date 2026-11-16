"""Painel com as análises que sustentam (ou não) a sugestão de um SKU."""

import altair as alt
import pandas as pd
import streamlit as st

from app.evidence import ALERTA, OK, build_evidence, build_history
from app.market import suggest_additions
from app.ui import load_market, load_series

_ICONES = {
    OK: ":green[:material/check_circle:]",
    ALERTA: ":orange[:material/warning:]",
}


def _peers(result: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    mesmo_subgrupo = (
        (result["bandeira"] == sku["bandeira"])
        & (result["grupo"] == sku["grupo"])
        & (result["subgrupo"] == sku["subgrupo"])
        & ~result["quadrante"].isin(["em_maturacao", "poucos_dados", "sem_comparaveis"])
    )
    return result[mesmo_subgrupo]


def _evidence_block(sku: pd.Series) -> None:
    for status, texto in build_evidence(sku):
        icone = _ICONES.get(status, ":gray[:material/info:]")
        st.markdown(f"{icone} {texto}")
    st.markdown("**História do produto**")
    for frase in build_history(sku, pd.Timestamp.today()):
        st.markdown(f":gray[:material/info:] {frase}")


def _monthly_chart(sku: pd.Series, media_subgrupo: float) -> None:
    serie = load_series()
    serie = serie[
        (serie["bandeira"] == sku["bandeira"]) & (serie["cod_produto"] == sku["cod_produto"])
    ]
    if serie.empty:
        st.info("Sem série mensal para este SKU.")
        return
    meses = pd.date_range(serie["mes_ref"].min(), load_series()["mes_ref"].max(), freq="MS")
    serie = serie.set_index("mes_ref")[["venda", "qtde"]]
    serie = serie.reindex(meses).fillna(0).rename_axis("mes").reset_index()

    barras = (
        alt.Chart(serie)
        .mark_bar()
        .encode(
            x=alt.X("mes:T", title=None, timeUnit="yearmonth"),
            y=alt.Y("venda:Q", title="Venda (R$)"),
            tooltip=[
                alt.Tooltip("mes:T", timeUnit="yearmonth", title="Mês"),
                alt.Tooltip("venda:Q", format=",.0f"),
                alt.Tooltip("qtde:Q", format=",.0f", title="Unidades"),
            ],
        )
    )
    media = (
        alt.Chart(pd.DataFrame({"y": [media_subgrupo]}))
        .mark_rule(color="#d90f1c", strokeDash=[5, 4])
        .encode(y="y:Q")
    )
    st.altair_chart(alt.layer(barras, media), alt="Venda mensal do SKU")
    st.caption("Linha tracejada: venda média mensal do subgrupo.")


def _compare_block(result: pd.DataFrame, sku: pd.Series) -> None:
    peers = _peers(result, sku)
    comparacao = pd.DataFrame(
        {
            "Métrica": ["Venda média/mês (R$)", "Unidades/mês", "Margem %"],
            "Este SKU": [sku["venda_media_mes"], sku["qtde_media_mes"], sku["margem_pct"]],
            "Média do subgrupo": [
                sku["subgrupo_venda_media"],
                sku["subgrupo_qtde_media"],
                sku["subgrupo_margem_pct"],
            ],
        }
    )
    st.dataframe(
        comparacao,
        hide_index=True,
        column_config={
            "Este SKU": st.column_config.NumberColumn(format="%.2f"),
            "Média do subgrupo": st.column_config.NumberColumn(format="%.2f"),
        },
        alt="Comparação do SKU com a média do subgrupo",
    )
    st.markdown("**Quem sustenta o subgrupo** (maiores vendas, para onde a demanda pode ir)")
    melhores = peers[peers["cod_produto"] != sku["cod_produto"]].nlargest(5, "venda_media_mes")
    st.dataframe(
        melhores[["produto", "venda_media_mes", "margem_pct", "qtde_media_mes"]],
        hide_index=True,
        column_config={
            "produto": "Produto",
            "venda_media_mes": st.column_config.NumberColumn("Venda/mês", format="R$ %.0f"),
            "margem_pct": st.column_config.NumberColumn("Margem %", format="percent"),
            "qtde_media_mes": st.column_config.NumberColumn("Unid./mês", format="%.0f"),
        },
        alt="Maiores vendas do subgrupo",
    )


def _market_block(result: pd.DataFrame, sku: pd.Series) -> None:
    if pd.isna(sku["mercado_categoria"]):
        st.info("Sem categoria de mercado para este SKU: não dá para sugerir substitutos.")
        return
    st.markdown(f"**O que mais vende no mercado em {sku['mercado_categoria']} e não temos**")
    nao_temos = suggest_additions(
        load_market(),
        set(result["cod_barras"].astype(str)),
        sku["bandeira"],
        sku["mercado_categoria"],
    )
    if nao_temos.empty:
        st.caption("Não há itens relevantes fora do nosso mix nesta categoria.")
        return
    st.dataframe(
        nao_temos[["ranking", "item", "curva", "preco_medio", "crescimento"]],
        hide_index=True,
        column_config={
            "ranking": st.column_config.NumberColumn("Rank", format="%d"),
            "item": "Item",
            "curva": "Curva",
            "preco_medio": st.column_config.NumberColumn("Preço médio", format="R$ %.2f"),
            "crescimento": st.column_config.NumberColumn("Cresc. vs ano ant.", format="percent"),
        },
        alt="Itens do mercado que não temos",
    )


def render_sku_detail(result: pd.DataFrame, sku: pd.Series) -> None:
    """Mostra as análises de um SKU. `result` é o resultado completo (para os comparáveis)."""
    with st.container(border=True):
        st.subheader(f"{sku['produto']} · {sku['bandeira']}")
        st.caption(
            f"Cód. {sku['cod_produto']} · barras {sku['cod_barras']} · "
            f"{sku['departamento']} › {sku['grupo']} › {sku['subgrupo']} · "
            f"{int(sku['skus_no_subgrupo'])} SKUs no subgrupo"
        )
        esquerda, direita = st.columns([2, 3])
        with esquerda:
            st.markdown("**Por que está na lista**")
            _evidence_block(sku)
        with direita:
            aba1, aba2, aba3 = st.tabs(["Evolução", "No subgrupo", "Mercado"])
            with aba1:
                _monthly_chart(sku, sku["subgrupo_venda_media"])
            with aba2:
                _compare_block(result, sku)
            with aba3:
                _market_block(result, sku)
