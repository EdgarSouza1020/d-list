"""D-LIST: a tela dos itens sugeridos. Abre por `python main.py`.

Em cima, a lista de itens sugeridos (filtros na lateral). Clique em uma linha para ver embaixo
o item no ranking do subgrupo (nosso), o ranking da categoria no mercado e as vendas por mês.
"""

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from app import config
from app.dossie import tabela_mercado, tabela_meses, tabela_subgrupo
from app.formato import (
    AJUDA_MERCADO, ajuda_subgrupo, brl, cor_decil, estilo_subgrupo, estilo_tabela_mercado,
    inteiro, mes_ano_curto, para_excel, percentual, periodo_interno, periodo_mercado,
    rotulo_mercado, rotulo_posicao,
)

st.set_page_config(page_title="D-List", page_icon=":material/inventory_2:", layout="wide")


@st.cache_data
def carregar(versao: float) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Lê os parquets do último cálculo. `versao` (data do arquivo) renova o cache."""
    del versao
    return (pd.read_parquet(config.RESULT_PATH), pd.read_parquet(config.SERIES_PATH),
            pd.read_parquet(config.MARKET_PATH))


if not config.RESULT_PATH.exists():
    st.error("Ainda não há resultado. Rode `python main.py` primeiro.")
    st.stop()

resultado, serie, mercado = carregar(config.RESULT_PATH.stat().st_mtime)
quando = pd.Timestamp(config.RESULT_PATH.stat().st_mtime, unit="s", tz="UTC")
quando = quando.tz_convert("America/Sao_Paulo")

# ---------------------------------------------------------------- filtros
with st.sidebar:
    st.title("D-List")
    st.caption(f"Análise gerada em {quando:%d/%m/%Y %H:%M}")
    bandeira = st.segmented_control("Bandeira", ["Todas", "Rede Top", "Preceiro"],
                                    default="Todas") or "Todas"

sugeridos = resultado[resultado["sugerido_dlist"]].copy()
if bandeira != "Todas":
    sugeridos = sugeridos[sugeridos["bandeira"] == bandeira]

with st.sidebar:
    departamento = st.selectbox(
        "Departamento", ["Todos", *sorted(sugeridos["departamento"].unique())]
    )
    if departamento != "Todos":
        sugeridos = sugeridos[sugeridos["departamento"] == departamento]
    comprador = st.selectbox("Comprador", ["Todos", *sorted(sugeridos["comprador"].unique())])
    if comprador != "Todos":
        sugeridos = sugeridos[sugeridos["comprador"] == comprador]
    busca = st.text_input("Buscar produto ou código")
    if busca:
        achou = sugeridos["produto"].str.contains(busca, case=False, regex=False) | (
            sugeridos["cod_produto"].astype(str).str.contains(busca, regex=False)
        ) | sugeridos["cod_barras"].astype(str).str.contains(busca, regex=False)
        sugeridos = sugeridos[achou]

sugeridos = sugeridos.sort_values("valor_estoque", ascending=False)

# ---------------------------------------------------------------- lista
st.title("Itens sugeridos para a D-List")
periodos = periodo_interno(resultado["mes_referencia"].iloc[0])
texto_mercado = resultado["mercado_periodo"].dropna()
with st.container(border=True):
    interno, externo = st.columns(2)
    interno.markdown(
        "**Dados internos (nossas vendas)**  \n"
        f"Ano móvel = últimos 12 meses fechados: **{periodos['ano_movel']}**.  \n"
        f"A variação compara com os 12 meses anteriores ({periodos['ano_anterior']})."
    )
    if len(texto_mercado):
        externo.markdown(
            "**Mercado (Nielsen)**  \n"
            f"Período (coluna *Periods*): **{periodo_mercado(texto_mercado.iloc[0])}**.  \n"
            "A variação compara com o mesmo período do ano anterior."
        )
    else:
        externo.markdown("**Mercado (Nielsen)**  \nSem dados de mercado.")
with st.container(horizontal=True):
    st.metric("Itens na lista", inteiro(len(sugeridos)), border=True)
    st.metric("Estoque parado (a custo)", brl(sugeridos["valor_estoque"].sum()), border=True)
    st.metric("Venda dos itens no ano móvel", brl(sugeridos["venda"].sum()), border=True,
              help="Soma da venda dos itens listados nos últimos 12 meses fechados.")

if sugeridos.empty:
    st.info("Nenhum item com esses filtros.")
    st.stop()

posicao = sugeridos["posicao_venda_subgrupo"]
tabela = pd.DataFrame({
    "Bandeira": sugeridos["bandeira"],
    "Produto": sugeridos["produto"],
    "Código": sugeridos["cod_produto"],
    "Subgrupo": sugeridos["subgrupo"],
    "Comprador": sugeridos["comprador"],
    "Posição (venda)": [
        rotulo_posicao(p, n) for p, n in zip(posicao, sugeridos["skus_no_subgrupo"])
    ],
    "Decil": np.ceil(posicao * 10 / sugeridos["skus_no_subgrupo"]).astype(int),
    "Mercado": [
        rotulo_mercado(p, c)
        for p, c in zip(sugeridos["performance_mercado"], sugeridos["mercado_curva"])
    ],
    "Faturamento do item no mercado – 52 semanas (R$)": sugeridos["mercado_valor"],
    "Estoque (R$ a custo)": sugeridos["valor_estoque"],
})
estilo = (
    tabela.style.map(cor_decil, subset=["Decil"])
    .format({"Estoque (R$ a custo)": brl, "Faturamento do item no mercado – 52 semanas (R$)": brl})
)
st.caption("Clique em uma linha para ver o detalhe do item embaixo.")
evento = st.dataframe(
    estilo, hide_index=True, width="stretch", height=320, on_select="rerun",
    selection_mode="single-row", key="lista",
    column_config={"Mercado": st.column_config.TextColumn("Mercado", help=AJUDA_MERCADO)},
)
linhas = evento.selection.rows
item = sugeridos.iloc[linhas[0] if linhas else 0]

# ---------------------------------------------------------------- detalhe
st.divider()
st.subheader(f"{item['produto']}")
st.caption(f"{item['bandeira']} · código {item['cod_produto']} · código de barras "
           f"{item['cod_barras']} · {item['departamento']} › {item['grupo']} › {item['subgrupo']} "
           f"· comprador {item['comprador']} · gerente {item['gerente']}")

sub = tabela_subgrupo(resultado, item)
eu = sub[sub["e_este"]].iloc[0]
with st.container(horizontal=True):
    st.metric("Posição (venda)", rotulo_posicao(eu["posicao"], len(sub)), border=True)
    st.metric("Decil (1 melhor, 10 pior)", f"{eu['decil']}", border=True)
    st.metric("Curva ABC", str(eu["curva"]), border=True)
    st.metric("Mercado", rotulo_mercado(item["performance_mercado"], item["mercado_curva"]),
              border=True, help=AJUDA_MERCADO)
    st.metric("Faturamento do item no mercado – 52 semanas", brl(item["mercado_valor"]),
              border=True, help="Quanto o item faturou no mercado (Nielsen) no período do topo. "
              "É o faturamento do item, não o da categoria.")
    st.metric("Estoque (a custo)", brl(item["valor_estoque"]), border=True)
    lojas_da_bandeira = len(config.LOJAS_POR_BANDEIRA[item["bandeira"]])
    st.metric("Lojas com o item ativo", f"{int(item['lojas_ativas'])} de {lojas_da_bandeira}",
              border=True, help="Em quantas lojas da bandeira o item não está bloqueado.")
st.info(item["motivo"], icon=":material/info:")

aba_nossa, aba_mercado, aba_meses = st.tabs(
    ["Subgrupo (nosso)", "Mercado", "Vendas mês a mês"]
)

with aba_nossa:
    st.caption(
        f"Nossas vendas no ano móvel ({periodos['ano_movel']}). Posição e decil seguem a venda "
        "média por mês (a mesma usada no quadrante); as medianas são para referência. Em "
        "vermelho, o que está abaixo da mediana do subgrupo. Price Index = nosso preço médio ÷ "
        "preço médio do mercado (100 = igual). Var. % da nossa venda: ano móvel contra os 12 "
        "meses anteriores; Var. % do mercado: período do mercado contra o mesmo período do ano "
        "anterior."
    )
    estilo_nossa = estilo_subgrupo(sub, periodos["ano_movel_curto"])
    st.dataframe(
        estilo_nossa, hide_index=True, width="stretch", height=420,
        column_config={
            nome: st.column_config.Column(nome, help=ajuda)
            for nome, ajuda in ajuda_subgrupo(periodos["ano_movel_curto"]).items()
        },
    )
    with st.expander("Como conferir a mediana do subgrupo"):
        st.markdown(
            "A **mediana de venda do subgrupo** é a mediana da coluna *Mediana venda/mês (R$)* "
            f"entre os **{len(sub)} itens listados acima**: ordene os valores e pegue o do meio "
            "(com quantidade par de itens, a média dos dois do meio). No Excel: "
            "`=MEDIANA(coluna)`. O mesmo vale para unidades e margem %. Baixe a tabela abaixo "
            "para conferir."
        )
        st.download_button(
            "Baixar a tabela do subgrupo (Excel)", para_excel(estilo_nossa.data),
            file_name=f"subgrupo_{item['bandeira']}_{item['cod_produto']}.xlsx".replace(" ", "_"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

with aba_mercado:
    if pd.isna(item["mercado_categoria"]):
        st.info("Este item não aparece na pesquisa de mercado (o código de barras não foi "
                "encontrado).")
    else:
        mkt = tabela_mercado(mercado, resultado, item)
        st.caption(
            f"Categoria **{item['mercado_categoria']}** · {len(mkt)} itens · período (coluna "
            f"*Periods*): **{periodo_mercado(item['mercado_periodo'])}** · Var. % = contra o "
            "mesmo período do ano anterior."
        )
        mercado_completo = mkt
        mostrar = st.segmented_control(
            "Mostrar", ["Em torno do item", "Categoria inteira", "Só o que está no nosso mix"],
            default="Em torno do item",
        ) or "Em torno do item"
        if mostrar == "Em torno do item":
            centro = int(mkt.index[mkt["e_este"]][0]) if mkt["e_este"].any() else 0
            mkt = mkt.iloc[max(0, centro - 15): centro + 16]
        elif mostrar == "Só o que está no nosso mix":
            mkt = mkt[mkt["mix"] == "sim"]
        mkt = mkt.reset_index(drop=True)
        estilo_mercado = estilo_tabela_mercado(mkt)
        st.dataframe(estilo_mercado, hide_index=True, width="stretch", height=480)
        st.download_button(
            "Baixar a categoria inteira (Excel)",
            para_excel(estilo_tabela_mercado(mercado_completo).data),
            file_name=f"mercado_{item['bandeira']}_{item['cod_produto']}.xlsx".replace(" ", "_"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

with aba_meses:
    historico = tabela_meses(serie, item, item["mes_referencia"])
    ano_movel = tabela_meses(serie, item, item["mes_referencia"], ultimos=12)
    rotulos = [mes_ano_curto(m) for m in ano_movel["mes_ref"]]
    if historico.empty or (historico["venda"] <= 0).all():
        st.info("O item não teve venda nos meses fechados.")
    else:
        st.caption(f"Gráficos: últimos 12 meses fechados ({periodos['ano_movel_curto']}); mês sem "
                   "venda aparece zerado. A tabela traz todo o histórico de venda do item.")
        grafico = ano_movel.assign(**{"Mês": rotulos})
        eixo_x = alt.X("Mês:N", sort=rotulos, title=None, axis=alt.Axis(labelAngle=0))
        esquerda, direita = st.columns(2)
        esquerda.markdown("**Venda por mês (R$)**")
        esquerda.altair_chart(
            alt.Chart(grafico).mark_bar().encode(
                x=eixo_x, y=alt.Y("venda:Q", title=None, axis=alt.Axis(format=",.0f")),
                tooltip=["Mês", alt.Tooltip("venda:Q", title="Venda (R$)", format=",.2f")],
            ),
            alt="Venda por mês dos últimos 12 meses",
        )
        direita.markdown("**Margem % de cada mês**")
        direita.altair_chart(
            alt.Chart(grafico).mark_line(point=True).encode(
                x=eixo_x, y=alt.Y("margem_pct:Q", title=None, axis=alt.Axis(format=".0%")),
                tooltip=["Mês", alt.Tooltip("margem_pct:Q", title="Margem %", format=".1%")],
            ),
            alt="Margem percentual de cada um dos últimos 12 meses",
        )
        historico = historico.iloc[::-1]  # o mês mais recente em cima
        exibe = pd.DataFrame({
            "Mês": [f"{m:%m/%Y}" for m in historico["mes_ref"]],
            "Venda (R$)": historico["venda"].to_numpy(),
            "Unidades": historico["qtde"].to_numpy(),
            "Margem (R$)": historico["margem"].to_numpy(),
            "Margem %": historico["margem_pct"].to_numpy(),
            "Preço médio (R$)": historico["pmv"].to_numpy(),
        })
        st.dataframe(
            exibe.style.format({
                "Venda (R$)": lambda v: brl(v, 2), "Unidades": inteiro,
                "Margem (R$)": lambda v: brl(v, 2), "Margem %": percentual,
                "Preço médio (R$)": lambda v: brl(v, 2),
            }, na_rep="-"),
            hide_index=True, width="stretch", height=360,
        )
