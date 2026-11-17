import altair as alt
import pandas as pd
import streamlit as st

from app.classify import MERCADO_CONFIRMA, MERCADO_CONTESTA, MERCADO_IGNORA, add_list
from app.ui import fmt_int, result_or_stop, selected_banners

st.title("Funil: de onde vem a lista")
st.caption(
    "Cada etapa restringe a anterior. Aqui você vê quantos itens sobram e testa como o "
    "mercado entra na lista principal (os números mudam na hora)."
)

MODOS = {
    "Só avisa (padrão)": MERCADO_CONTESTA,
    "Precisa confirmar": MERCADO_CONFIRMA,
    "Ignorar o mercado": MERCADO_IGNORA,
}
DESCRICAO = {
    MERCADO_CONTESTA: "O mercado só tira da lista principal o item que ele diz vender bem "
    "(vai para Revisar).",
    MERCADO_CONFIRMA: "O mercado precisa confirmar que o item é fraco. Era a regra de antes: "
    "poucos itens passam.",
    MERCADO_IGNORA: "Só conta a comparação dentro do nosso subgrupo.",
}

modo = MODOS[st.segmented_control("Como o mercado entra", list(MODOS), default="Só avisa (padrão)")
             or "Só avisa (padrão)"]
st.caption(DESCRICAO[modo])

df = result_or_stop()
df = add_list(df[df["bandeira"].isin(selected_banners())], modo)
avaliados = df[df["quadrante"].isin(["estrela", "nicho", "atencao", "d_list"])]
sugeridos = df[df["sugerido_dlist"]]
alta = sugeridos[sugeridos["prioridade"] == "alta"]
principal = df[df["lista"] == "principal"]
revisar = df[df["lista"] == "revisar"]
venda_total = avaliados["venda"].sum()

with st.grid(4, gap="medium"):
    st.metric("Lista principal", fmt_int(len(principal)), border=True, height="stretch")
    st.metric("Para revisar", fmt_int(len(revisar)), border=True, height="stretch")
    st.metric(
        "Venda da lista principal (12m)",
        f"{principal['venda'].sum() / venda_total:.2%}" if venda_total else "-",
        border=True, height="stretch",
        help="Quanto a lista principal representa da venda dos últimos 12 meses.",
    )
    st.metric(
        "Estoque parado a custo",
        f"R$ {fmt_int(principal['valor_estoque'].sum())}",
        border=True, height="stretch",
    )

etapas = pd.DataFrame(
    [
        ("1. SKUs avaliados", len(avaliados)),
        ("2. Quadrante D-List (venda e margem abaixo da mediana do subgrupo)",
         int((avaliados["quadrante"] == "d_list").sum())),
        ("3. Sugeridos (limite de 25% por subgrupo)", len(sugeridos)),
        ("4. Prioridade alta (pior quartil em giro e em margem)", len(alta)),
        ("5. Lista principal (o mercado não impede)", len(principal)),
    ],
    columns=["etapa", "itens"],
)
with st.container(border=True):
    st.subheader("Quantos itens sobram em cada etapa")
    st.altair_chart(
        alt.Chart(etapas)
        .mark_bar()
        .encode(
            y=alt.Y("etapa:N", title=None, sort=None, axis=alt.Axis(labelLimit=420)),
            x=alt.X("itens:Q", title="SKUs"),
            tooltip=["etapa", "itens"],
        ),
        alt="Funil de seleção de itens",
    )
    st.dataframe(etapas, hide_index=True, alt="Itens por etapa do funil")

with st.container(border=True):
    st.subheader("Por bandeira")
    julgados = ["estrela", "nicho", "atencao", "d_list"]
    por_bandeira = (
        df.groupby("bandeira")
        .agg(
            avaliados=("quadrante", lambda q: q.isin(julgados).sum()),
            lista_principal=("lista", lambda s: (s == "principal").sum()),
            para_revisar=("lista", lambda s: (s == "revisar").sum()),
        )
        .reset_index()
    )
    st.dataframe(por_bandeira, hide_index=True, alt="Resumo do funil por bandeira")
