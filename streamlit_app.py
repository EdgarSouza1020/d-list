"""D-LIST: a tela dos itens sugeridos. Abre por `python main.py`.

Em cima, a lista de itens sugeridos (filtros na lateral). Clique em uma linha para ver embaixo
o item no ranking do subgrupo (nosso), o ranking da categoria no mercado e as vendas por mês.
"""

import numpy as np
import pandas as pd
import streamlit as st

from app import config
from app.dossie import tabela_mercado, tabela_meses, tabela_subgrupo
from app.formato import (
    ROTULO_LISTA, ROTULO_MERCADO, brl, cor_decil, estilo_subgrupo, estilo_tabela_mercado,
    inteiro, para_excel, percentual, periodo_interno, periodo_mercado, rotulo_posicao,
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
    listas = st.multiselect(
        "Lista", list(ROTULO_LISTA.values()),
        default=[ROTULO_LISTA["principal"], ROTULO_LISTA["revisar"]],
        help="Principal: para decidir. Revisar: o mercado diz que o item vende bem, vale "
        "conferir antes. Outros: sugeridos sem prioridade.",
    )

sugeridos = resultado[resultado["sugerido_dlist"]].copy()
sugeridos["lista_rotulo"] = sugeridos["lista"].map(ROTULO_LISTA)
sugeridos = sugeridos[sugeridos["lista_rotulo"].isin(listas)]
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

ordem = {"principal": 0, "revisar": 1, "outros": 2}
sugeridos = sugeridos.assign(_o=sugeridos["lista"].map(ordem)).sort_values(
    ["_o", "valor_estoque"], ascending=[True, False]
)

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
            "**Mercado (Scantrack)**  \n"
            f"Período (coluna *Periods*): **{periodo_mercado(texto_mercado.iloc[0])}**.  \n"
            "A variação compara com o mesmo período do ano anterior."
        )
    else:
        externo.markdown("**Mercado (Scantrack)**  \nSem dados de mercado.")
with st.container(horizontal=True):
    st.metric("Itens na lista", inteiro(len(sugeridos)), border=True)
    st.metric("Estoque parado (a custo)", brl(sugeridos["valor_estoque"].sum()), border=True)
    media_lojas = sugeridos["lojas_ativas"].mean()
    st.metric("Lojas com o item ativo (média)",
              "-" if pd.isna(media_lojas) else f"{media_lojas:.1f}".replace(".", ","), border=True)

if sugeridos.empty:
    st.info("Nenhum item com esses filtros.")
    st.stop()

posicao = sugeridos["posicao_venda_subgrupo"]
tabela = pd.DataFrame({
    "Lista": sugeridos["lista_rotulo"],
    "Bandeira": sugeridos["bandeira"],
    "Produto": sugeridos["produto"],
    "Código": sugeridos["cod_produto"],
    "Subgrupo": sugeridos["subgrupo"],
    "Comprador": sugeridos["comprador"],
    "Posição (venda)": [
        rotulo_posicao(p, n) for p, n in zip(posicao, sugeridos["skus_no_subgrupo"])
    ],
    "Decil": np.ceil(posicao * 10 / sugeridos["skus_no_subgrupo"]).astype(int),
    "Mercado": sugeridos["sinal_mercado"].map(ROTULO_MERCADO),
    "Estoque (R$ a custo)": sugeridos["valor_estoque"],
})
estilo = (
    tabela.style.map(cor_decil, subset=["Decil"])
    .format({"Estoque (R$ a custo)": brl})
)
st.caption("Clique em uma linha para ver o detalhe do item embaixo.")
evento = st.dataframe(
    estilo, hide_index=True, width="stretch", height=320, on_select="rerun",
    selection_mode="single-row", key="lista",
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
    st.metric("Lista", ROTULO_LISTA[item["lista"]], border=True)
    st.metric("Posição (venda)", rotulo_posicao(eu["posicao"], len(sub)), border=True)
    st.metric("Decil (1 melhor, 10 pior)", f"{eu['decil']}", border=True)
    st.metric("Curva ABC", str(eu["curva"]), border=True)
    st.metric("Mercado", ROTULO_MERCADO[item["sinal_mercado"]], border=True)
    st.metric("Estoque (a custo)", brl(item["valor_estoque"]), border=True)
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
    estilo_nossa = estilo_subgrupo(sub)
    st.dataframe(estilo_nossa, hide_index=True, width="stretch", height=420)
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
    meses = tabela_meses(serie, item)
    if meses.empty:
        st.info("Sem vendas nos meses fechados.")
    else:
        esquerda, direita = st.columns(2)
        base = meses.set_index("mes_ref")
        esquerda.caption("Venda por mês (R$)")
        esquerda.bar_chart(base["venda"])
        direita.caption("Margem % por mês")
        direita.line_chart(base["margem_pct"])
        exibe = pd.DataFrame({
            "Mês": meses["mes_ref"].dt.strftime("%m/%Y"), "Venda (R$)": meses["venda"],
            "Unidades": meses["qtde"], "Margem (R$)": meses["margem"],
            "Margem %": meses["margem_pct"], "Preço médio (R$)": meses["pmv"],
        })
        st.dataframe(
            exibe.style.format({
                "Venda (R$)": lambda v: brl(v, 2), "Unidades": inteiro,
                "Margem (R$)": lambda v: brl(v, 2), "Margem %": percentual,
                "Preço médio (R$)": lambda v: brl(v, 2),
            }, na_rep="-"),
            hide_index=True, width="stretch",
        )
