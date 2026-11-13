import pandas as pd
import streamlit as st

from app.ui import result_or_stop, with_decisions

st.title("Consulta de SKU")

df = with_decisions(result_or_stop())
busca = st.text_input("Código, código de barras ou parte do nome", placeholder="ex.: 1023020")

if not busca.strip():
    st.stop()

termo = busca.strip().lower()
achados = df[
    (df["cod_produto"].astype(str) == termo)
    | (df["cod_barras"].astype(str).str.lstrip("0") == termo.lstrip("0"))
    | df["produto"].str.lower().str.contains(termo, regex=False, na=False)
].head(20)

if achados.empty:
    st.warning("Nenhum SKU encontrado. Ele pode ter sido removido pelas regras de elegibilidade.")
    st.stop()

for linha in achados.itertuples():
    with st.container(border=True):
        st.subheader(f"{linha.produto} · {linha.bandeira}")
        st.caption(
            f"Cód. {linha.cod_produto} · barras {linha.cod_barras} · "
            f"{linha.departamento} › {linha.grupo} › {linha.subgrupo}"
        )
        margem = "-" if pd.isna(linha.margem_pct) else f"{linha.margem_pct:.1%}"
        with st.container(horizontal=True):
            st.metric("Quadrante", linha.quadrante_rotulo, border=True)
            st.metric("Venda média/mês", f"R$ {linha.venda_media_mes:,.0f}", border=True)
            st.metric("Margem %", margem, border=True)
            st.metric("Unid./mês", f"{linha.qtde_media_mes:,.0f}", border=True)
        st.write(linha.motivo)
        if linha.sugerido_dlist:
            decisao = linha.decisao if isinstance(linha.decisao, str) else "pendente"
            st.warning(f"Sugerido para D-List ({linha.forca_sugestao}). Decisão: {decisao}")
        if isinstance(linha.mercado_categoria, str):
            st.caption(
                f"Mercado: {linha.mercado_categoria}, rank {linha.mercado_ranking} de "
                f"{linha.mercado_itens_categoria}, curva {linha.mercado_curva}"
            )
