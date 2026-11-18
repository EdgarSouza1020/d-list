import streamlit as st

from app.ui import sidebar_filters

st.set_page_config(page_title="D-List", page_icon=":material/inventory_2:", layout="wide")

paginas = st.navigation(
    [
        st.Page("app_pages/resumo.py", title="Resumo", icon=":material/dashboard:", default=True),
        st.Page("app_pages/funil.py", title="Funil", icon=":material/filter_alt:"),
        st.Page("app_pages/novos.py", title="Itens novos", icon=":material/new_releases:"),
        st.Page("app_pages/acompanhamento.py", title="Entradas e saídas",
                icon=":material/swap_vert:"),
        st.Page("app_pages/quadrantes.py", title="Quadrantes", icon=":material/scatter_plot:"),
        st.Page("app_pages/sugestoes.py", title="Sugestões", icon=":material/rule:"),
        st.Page("app_pages/consulta.py", title="Consulta de SKU", icon=":material/search:"),
    ]
)
sidebar_filters()
paginas.run()
