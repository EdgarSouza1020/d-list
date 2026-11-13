import streamlit as st

from app.decisions import STATUS, record_decision
from app.detail import render_sku_detail
from app.ui import result_or_stop, selected_banners, with_decisions

st.title("Prioridades de D-List")

resultado = with_decisions(result_or_stop())
df = resultado[resultado["sugerido_dlist"] & resultado["bandeira"].isin(selected_banners())]

with st.container(horizontal=True, vertical_alignment="bottom"):
    departamentos = st.multiselect("Departamento", sorted(df["departamento"].dropna().unique()))
    so_pendentes = st.toggle("Só pendentes", value=True)
    incluir_medias = st.toggle("Incluir sugestões médias", value=False)

df = df[df["forca_sugestao"].isin(["forte", "media"] if incluir_medias else ["forte"])]
if departamentos:
    df = df[df["departamento"].isin(departamentos)]
if so_pendentes:
    df = df[df["decisao"].isna()]

df = df.sort_values(["forca_sugestao", "valor_estoque"], ascending=[True, False])

st.caption(f"{len(df)} SKUs. Clique em uma linha para ver as análises e decidir.")
colunas = [
    "bandeira", "cod_produto", "produto", "departamento", "subgrupo", "forca_sugestao",
    "venda_media_mes", "margem_pct", "qtde_media_mes", "valor_estoque", "mercado_ranking",
    "mercado_itens_categoria", "decisao",
]
evento = st.dataframe(
    df[colunas],
    hide_index=True,
    on_select="rerun",
    selection_mode="multi-row",
    column_config={
        "forca_sugestao": "Força",
        "venda_media_mes": st.column_config.NumberColumn("Venda média/mês", format="R$ %.0f"),
        "margem_pct": st.column_config.NumberColumn("Margem %", format="percent"),
        "qtde_media_mes": st.column_config.NumberColumn("Unid./mês", format="%.0f"),
        "valor_estoque": st.column_config.NumberColumn("Estoque a custo", format="R$ %.0f"),
        "mercado_ranking": st.column_config.NumberColumn("Rank no mercado", format="%d"),
        "mercado_itens_categoria": st.column_config.NumberColumn("Itens na categoria", format="%d"),
    },
    alt="Prioridades de D-List",
)
linhas = evento.selection.rows

if linhas:
    escolhidos = df.iloc[linhas]
    if len(escolhidos) == 1:
        render_sku_detail(resultado, escolhidos.iloc[0])
    with st.container(border=True):
        st.subheader(f"Decidir {len(escolhidos)} SKU(s)")
        with st.form("decisao"):
            status = st.segmented_control("Decisão", list(STATUS), default="aprovado")
            quem = st.text_input("Seu nome")
            motivo = st.text_area("Motivo (obrigatório ao recusar)")
            enviado = st.form_submit_button("Registrar", type="primary")
        if enviado:
            if not status or not quem.strip():
                st.error("Escolha a decisão e informe seu nome.")
            elif status == "recusado" and not motivo.strip():
                st.error("Informe o motivo da recusa.")
            else:
                for linha in escolhidos.itertuples():
                    record_decision(linha.bandeira, str(linha.cod_produto), status, quem, motivo)
                st.toast(f"{len(escolhidos)} decisão(ões) registrada(s)", icon=":material/check:")
                st.rerun()
