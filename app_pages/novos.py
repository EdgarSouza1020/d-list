import altair as alt
import pandas as pd
import streamlit as st

from app import config
from app.novos import ORDEM_SITUACOES
from app.ui import fmt_int, result_or_stop, selected_banners

st.title("Itens novos")
st.caption(
    "Itens que começaram a vender nos últimos 6 meses (a data é a da primeira venda). Durante "
    "os primeiros 90 dias o item está em maturação e não é julgado. O alerta avisa cedo, mas "
    "não é sugestão de D-LIST."
)

df = result_or_stop()
if "novo_6m" not in df:
    st.error("Recalcule a análise para ver os itens novos (botão na barra lateral).")
    st.stop()
df = df[df["bandeira"].isin(selected_banners())]
novos = df[df["novo_6m"]]

with st.grid(4, gap="medium"):
    st.metric("SKUs no sortimento", fmt_int(df["cod_produto"].nunique()), border=True,
              height="stretch")
    st.metric("SKUs novos (6 meses)", fmt_int(novos["cod_produto"].nunique()), border=True,
              height="stretch")
    st.metric("Em alerta", fmt_int(novos.loc[novos["alerta_maturacao"], "cod_produto"].nunique()),
              border=True,
              height="stretch",
              help="Ainda sem nota, mas no pior quartil do subgrupo em unidades e margem.")
    st.metric("Sugestões de D-LIST entre os novos",
              fmt_int(novos.loc[novos["situacao_novo"] == ORDEM_SITUACOES[3], "cod_produto"]
                      .nunique()), border=True,
              height="stretch")

with st.container(border=True):
    st.subheader("Onde estão os SKUs novos")
    funil = (
        novos["situacao_novo"].value_counts().reindex(ORDEM_SITUACOES, fill_value=0)
        .rename_axis("situação").reset_index(name="SKUs")
    )
    st.altair_chart(
        alt.Chart(funil).mark_bar().encode(
            y=alt.Y("situação:N", sort=ORDEM_SITUACOES, title=None),
            x=alt.X("SKUs:Q"), tooltip=["situação", "SKUs"],
        ),
        alt="SKUs novos por situação",
    )

with st.container(border=True):
    st.subheader("Alertas: ainda em avaliação, mas já fracos")
    alertas = novos[novos["alerta_maturacao"]].sort_values("ritmo_qtde_mes")
    colunas = ["bandeira", "cod_barras", "produto", "departamento", "subgrupo", "comprador",
               "primeira_venda", "ritmo_meses", "ritmo_qtde_mes", "ritmo_margem_pct"]
    st.dataframe(
        alertas[colunas], hide_index=True, alt="Itens novos em alerta",
        column_config={
            "primeira_venda": st.column_config.DateColumn("Primeira venda", format="MM/YYYY"),
            "ritmo_meses": st.column_config.NumberColumn("Meses de venda", format="%d"),
            "ritmo_qtde_mes": st.column_config.NumberColumn("Un./mês", format="%.1f"),
            "ritmo_margem_pct": st.column_config.NumberColumn("Margem %", format="percent"),
        },
    )

with st.container(border=True):
    st.subheader("Foto de cada mês")
    if config.NOVOS_HISTORY_PATH.exists():
        historico = pd.read_parquet(config.NOVOS_HISTORY_PATH)
        historico = historico[historico["bandeira"].isin(["Total", *selected_banners()])]
        st.dataframe(historico, hide_index=True, alt="Foto mensal dos itens novos")
