"""Carregamento e filtros compartilhados pelas páginas do app Streamlit."""

import pandas as pd
import streamlit as st

from app import config
from app.classify import ROTULOS_QUADRANTE
from app.decisions import load_decisions

BANDEIRAS = ["Rede Top", "Preceiro"]
LISTA_ORDEM = ["principal", "revisar", "outros"]


def fmt_int(valor: float) -> str:
    """Número inteiro com ponto de milhar: 12345 -> '12.345'."""
    return f"{valor:,.0f}".replace(",", ".")


@st.cache_data(ttl="10m")
def load_result() -> pd.DataFrame:
    """Resultado do último cálculo (gerado por `python main.py`)."""
    df = pd.read_parquet(config.RESULT_PATH)
    df["quadrante_rotulo"] = df["quadrante"].map(ROTULOS_QUADRANTE)
    return df


@st.cache_data(ttl="10m")
def load_series() -> pd.DataFrame:
    """Vendas mensais dos SKUs candidatos."""
    return pd.read_parquet(config.SERIES_PATH)


@st.cache_data(ttl="10m")
def load_market() -> pd.DataFrame:
    """Base de mercado já ranqueada por categoria."""
    return pd.read_parquet(config.MARKET_PATH)


def result_or_stop() -> pd.DataFrame:
    if not config.RESULT_PATH.exists():
        st.error("Ainda não há resultado. Rode `python main.py` primeiro.")
        st.stop()
    return load_result()


def with_decisions(df: pd.DataFrame) -> pd.DataFrame:
    """Junta a decisão já tomada (se houver) a cada SKU."""
    decisoes = load_decisions().rename(columns={"status": "decisao"})
    decisoes = decisoes[["bandeira", "cod_produto", "decisao", "decidido_por", "motivo"]]
    decisoes = decisoes.rename(columns={"motivo": "motivo_decisao"})
    return df.merge(decisoes, on=["bandeira", "cod_produto"], how="left")


def selected_banners() -> list[str]:
    escolha = st.session_state.get("bandeira") or "Todas"
    return BANDEIRAS if escolha == "Todas" else [escolha]


LOGOS = {"Rede Top": "rt.jpg", "Preceiro": "pr.jpg"}


def _recalcular() -> None:
    """Roda a análise completa a partir da tela e recarrega os dados."""
    from app import analise  # pylint: disable=import-outside-toplevel

    try:
        with st.spinner("Recalculando a análise (cerca de 2 minutos)..."):
            analise.main()
    except Exception as erro:  # pylint: disable=broad-exception-caught
        st.error(f"Não consegui recalcular: {erro}")
        return
    st.cache_data.clear()
    st.rerun()


def sidebar_filters() -> None:
    with st.sidebar:
        with st.container(horizontal=True, horizontal_alignment="center"):
            for bandeira in selected_banners():
                st.image(str(config.ASSETS_DIR / LOGOS[bandeira]), width=110)
        st.segmented_control("Bandeira", ["Todas", *BANDEIRAS], default="Todas", key="bandeira")
        st.divider()
        if config.RESULT_PATH.exists():
            quando = pd.Timestamp(config.RESULT_PATH.stat().st_mtime, unit="s", tz="UTC")
            quando = quando.tz_convert("America/Sao_Paulo")
            st.caption(f"Última análise: {quando:%d/%m/%Y %H:%M}")
        if st.button("Recalcular análise", icon=":material/refresh:", width="stretch"):
            _recalcular()
