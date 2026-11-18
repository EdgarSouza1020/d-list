import altair as alt
import pandas as pd
import streamlit as st

from app import config
from app.novos import mes_saidas_confirmadas, quebra
from app.ui import fmt_int, selected_banners

st.title("Entradas e saídas do sortimento")
st.caption(
    "Entrou = começou a vender no mês. Saiu = 3 meses fechados sem vender (por isso as saídas "
    "aparecem com 3 meses de atraso). A venda dos novos é bruta: não desconta o que o item "
    "tirou de outros itens."
)

if not config.MONTHLY_PATH.exists():
    st.error("Recalcule a análise para ver o acompanhamento (botão na barra lateral).")
    st.stop()


@st.cache_data(ttl="10m")
def _base() -> pd.DataFrame:
    return pd.read_parquet(config.MONTHLY_PATH)


base = _base()
base = base[base["bandeira"].isin(selected_banners())]
meses = sorted(base["mes"].unique(), reverse=True)
if not meses:
    st.info("Sem dados para a bandeira escolhida.")
    st.stop()

escolhas = {"Rede toda": None, "Bandeira": "bandeira", "Departamento": "departamento",
            "Grupo": "grupo", "Subgrupo": "subgrupo", "Comprador": "comprador",
            "Gerente": "gerente"}
col_mes, col_por = st.columns(2)
mes = pd.Timestamp(col_mes.selectbox("Mês", meses, format_func=lambda m: f"{m:%m/%Y}"))
por = escolhas[col_por.selectbox("Quebrar por", list(escolhas))]
st.caption(f"Saídas e venda perdida: {mes_saidas_confirmadas(mes):%m/%Y}, o último mês "
           "com saída já confirmada.")

total = quebra(base, mes).iloc[0]
with st.grid(5, gap="small"):
    st.metric("SKUs que entraram", fmt_int(total["entraram"]), border=True, height="stretch")
    st.metric("SKUs que saíram", fmt_int(total["sairam"]), border=True, height="stretch")
    st.metric("Venda dos novos no mês", f"R$ {fmt_int(total['venda_novos'])}", border=True,
              height="stretch")
    st.metric("% do faturamento", f"{total['pct_venda_novos']:.1%}", border=True,
              height="stretch")
    st.metric("Venda mensal perdida", f"R$ {fmt_int(total['venda_perdida'])}", border=True,
              height="stretch", help="Média mensal dos 12 meses até a saída dos itens que saíram.")

with st.container(border=True):
    st.subheader("Entraram e saíram, mês a mês")
    por_mes = base.groupby("mes")[["entraram", "sairam", "venda_novos", "venda_total"]].sum()
    por_mes = por_mes.reset_index().tail(24)
    por_mes.loc[por_mes["mes"] > mes_saidas_confirmadas(por_mes["mes"].max()), "sairam"] = None
    longo = por_mes.melt("mes", ["entraram", "sairam"], var_name="movimento", value_name="SKUs")
    st.altair_chart(
        alt.Chart(longo.dropna()).mark_bar().encode(
            x=alt.X("yearmonth(mes):T", title=None), y=alt.Y("SKUs:Q"),
            xOffset="movimento:N", color=alt.Color("movimento:N", title=None),
            tooltip=["mes", "movimento", "SKUs"],
        ),
        alt="SKUs que entraram e saíram por mês",
    )

with st.container(border=True):
    st.subheader("Detalhe")
    detalhe = quebra(base, mes, por)
    st.dataframe(
        detalhe, hide_index=True, alt="Entradas e saídas no mês",
        column_config={
            "venda_novos": st.column_config.NumberColumn("Venda dos novos", format="R$ %.0f"),
            "venda_perdida": st.column_config.NumberColumn("Venda perdida", format="R$ %.0f"),
            "venda_total": st.column_config.NumberColumn("Venda total", format="R$ %.0f"),
            "pct_venda_novos": st.column_config.NumberColumn("% do fat.", format="percent"),
        },
    )
