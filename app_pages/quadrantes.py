import altair as alt
import streamlit as st

from app.ui import result_or_stop, selected_banners

st.title("Quadrantes por subgrupo")
st.caption("Cada ponto é um SKU. Posição = percentil dentro do subgrupo (1 = melhor).")

df = result_or_stop()
df = df[df["bandeira"].isin(selected_banners()) & df["pct_venda"].notna()]

with st.container(horizontal=True):
    departamento = st.selectbox("Departamento", sorted(df["departamento"].dropna().unique()))
    grupos = sorted(df.loc[df["departamento"] == departamento, "grupo"].dropna().unique())
    grupo = st.selectbox("Grupo", grupos)
    subgrupos = sorted(df.loc[df["grupo"] == grupo, "subgrupo"].dropna().unique())
    subgrupo = st.selectbox("Subgrupo", subgrupos)

dados = df[(df["grupo"] == grupo) & (df["subgrupo"] == subgrupo)]

if dados.empty:
    st.info("Sem SKUs avaliáveis neste subgrupo.")
    st.stop()

pontos = (
    alt.Chart(dados)
    .mark_circle(size=90, opacity=0.8)
    .encode(
        x=alt.X("pct_venda:Q", title="Venda R$ (percentil)", scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("pct_margem_pct:Q", title="Margem % (percentil)", scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("quadrante_rotulo:N", title="Quadrante"),
        tooltip=[
            "bandeira",
            "produto",
            "quadrante_rotulo",
            alt.Tooltip("venda_media_mes:Q", title="Venda média/mês", format=",.0f"),
            alt.Tooltip("margem_pct:Q", title="Margem %", format=".1%"),
            "forca_sugestao",
        ],
    )
    .properties(height=420)
)
linha_x = alt.Chart().mark_rule(color="gray", strokeDash=[4, 4]).encode(x=alt.datum(0.5))
linha_y = alt.Chart().mark_rule(color="gray", strokeDash=[4, 4]).encode(y=alt.datum(0.5))

with st.container(border=True):
    st.altair_chart(
        alt.layer(pontos, linha_x, linha_y), alt="Venda e margem em percentil dos SKUs"
    )

st.dataframe(
    dados[
        [
            "bandeira",
            "cod_produto",
            "produto",
            "quadrante_rotulo",
            "venda_media_mes",
            "margem_pct",
            "qtde_media_mes",
            "forca_sugestao",
        ]
    ],
    hide_index=True,
    column_config={
        "venda_media_mes": st.column_config.NumberColumn("Venda média/mês", format="R$ %.0f"),
        "margem_pct": st.column_config.NumberColumn("Margem %", format="percent"),
        "qtde_media_mes": st.column_config.NumberColumn("Unid./mês", format="%.0f"),
    },
    alt="SKUs do subgrupo selecionado",
)
