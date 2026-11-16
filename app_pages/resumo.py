import altair as alt
import streamlit as st

from app.ui import fmt_int, result_or_stop, selected_banners, with_decisions

st.title("Resumo da D-List")
st.caption("O foco são as sugestões **fortes**: itens no pior quartil do subgrupo em giro e "
           "margem, e que o mercado também confirma como fracos.")

df = with_decisions(result_or_stop())
df = df[df["bandeira"].isin(selected_banners())]
fortes = df[df["sugerido_dlist"] & (df["forca_sugestao"] == "forte")]
pendentes = fortes[fortes["decisao"].isna()]
avaliados = df[~df["quadrante"].isin(["em_maturacao", "poucos_dados"])]

with st.grid(4, gap="medium"):
    st.metric("Prioridades (fortes)", fmt_int(len(fortes)), border=True, height="stretch")
    st.metric("Aguardando decisão", fmt_int(len(pendentes)), border=True, height="stretch")
    st.metric(
        "Venda mensal em jogo",
        f"R$ {fmt_int(fortes['venda_media_mes'].sum())}",
        border=True,
        height="stretch",
    )
    st.metric(
        "Estoque parado a custo",
        f"R$ {fmt_int(fortes['valor_estoque'].sum())}",
        border=True,
        height="stretch",
    )

esquerda, direita = st.columns(2)

with esquerda, st.container(border=True):
    st.subheader("Prioridades por departamento")
    por_depto = fortes.groupby(["departamento", "bandeira"]).size().reset_index(name="skus")
    st.altair_chart(
        alt.Chart(por_depto)
        .mark_bar()
        .encode(
            y=alt.Y("departamento:N", title=None, sort="-x"),
            x=alt.X("skus:Q", title="SKUs prioritários"),
            color=alt.Color("bandeira:N", title="Bandeira"),
            tooltip=["departamento", "bandeira", "skus"],
        ),
        alt="Prioridades por departamento e bandeira",
    )

with direita, st.container(border=True):
    st.subheader("Onde está o estoque parado")
    st.caption("Subgrupos com maior valor em estoque (a custo) nas prioridades.")
    por_subgrupo = (
        fortes.groupby("subgrupo")["valor_estoque"].sum().nlargest(10).reset_index()
    )
    st.altair_chart(
        alt.Chart(por_subgrupo)
        .mark_bar()
        .encode(
            y=alt.Y("subgrupo:N", title=None, sort="-x"),
            x=alt.X("valor_estoque:Q", title="Estoque a custo (R$)"),
            tooltip=["subgrupo", alt.Tooltip("valor_estoque:Q", format=",.0f")],
        ),
        alt="Subgrupos com maior estoque parado nas prioridades",
    )

with st.container(border=True):
    st.subheader("Como o portfólio se distribui")
    st.caption("Todos os SKUs avaliados, por quadrante. As prioridades saem do quadrante D-List.")
    por_quadrante = (
        avaliados.groupby(["bandeira", "quadrante_rotulo"]).size().reset_index(name="skus")
    )
    st.altair_chart(
        alt.Chart(por_quadrante)
        .mark_bar()
        .encode(
            x=alt.X("quadrante_rotulo:N", title=None, sort="-y"),
            y=alt.Y("skus:Q", title="SKUs"),
            color=alt.Color("bandeira:N", title="Bandeira"),
            xOffset="bandeira:N",
            tooltip=["bandeira", "quadrante_rotulo", "skus"],
        ),
        alt="SKUs por quadrante e bandeira",
    )
