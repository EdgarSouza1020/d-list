"""A análise completa: lê as bases, aplica a regra de negócio e grava o arquivo do Qlik.

Roda por `python main.py` e leva cerca de 2 minutos. O resultado é UM Excel
(`data/output/dlist_qlik.xlsx`) com tabelas planas; toda aba traz a coluna `data_geracao`.
"""

import pandas as pd

from app.classify import add_list, classify_items
from app.config import MERCADO_PATH, NOVOS_HISTORY_PATH, QLIK_PATH, INPUT_DIR
from app.data_io import list_input_files, load_data
from app.dicionario import tabela_dicionario
from app.market import (
    attach_market_context,
    dedupe_market,
    market_signal,
    normalize_market,
    rank_in_category,
)
from app.maturity import classify_maturity
from app.metrics import compute_metrics
from app.novos import base_mensal, marcar_alertas, marcar_novos, resumo_novos
from app.sales import (
    filter_eligible, keep_closed_months, normalize_sales, remove_excluded_departments,
)
from app.stock import keep_active_products, read_stock, stock_summary


def load_all_sales() -> pd.DataFrame:
    """Vendas mensais: o parquet que o gestor gera (vendas.parquet) ou, na falta dele, os
    Excel por ano (2024.xlsx, 2025.xlsx...)."""
    parquet = INPUT_DIR / "vendas.parquet"
    if parquet.exists():
        return normalize_sales(load_data(parquet))
    arquivos = list_input_files(INPUT_DIR, "20??.xlsx")
    return pd.concat([normalize_sales(load_data(a)) for a in arquivos], ignore_index=True)


def guardar_foto_mensal(resumo: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta a foto do mês do funil dos itens novos à memória (rodar de novo no mesmo mês
    a substitui) e devolve o histórico inteiro."""
    historico = resumo
    if NOVOS_HISTORY_PATH.exists():
        antigo = pd.read_parquet(NOVOS_HISTORY_PATH)
        historico = pd.concat([antigo[~antigo["mes"].isin(resumo["mes"])], resumo])
    historico = historico.sort_values(["mes", "bandeira"]).reset_index(drop=True)
    historico.to_parquet(NOVOS_HISTORY_PATH, index=False)
    return historico


def _chave_sku(tabela: pd.DataFrame) -> pd.Series:
    """Chave para ligar as abas no Qlik: 'Rede Top|12345'."""
    return tabela["bandeira"] + "|" + tabela["cod_produto"].astype(str)


ROTULO_LISTA = {"principal": "1-Principal", "revisar": "2-Revisar", "outros": "3-Outros"}
ROTULO_MERCADO = {
    "confirma": "Também é fraco no mercado",
    "contesta": "Vende bem no mercado",
    "neutro": "Mercado neutro",
    "sem_dado": "Sem dado de mercado",
}


def lista_legivel(classificacao: pd.DataFrame) -> pd.DataFrame:
    """Uma aba para LER (e filtrar no Excel): só os itens sugeridos, em português, cada um ao
    lado da média do seu subgrupo. As abas seguintes são as tabelas técnicas do Qlik."""
    d = classificacao[classificacao["sugerido_dlist"]].copy()
    d["_ordem"] = d["lista"].map({"principal": 0, "revisar": 1, "outros": 2})
    d = d.sort_values(["_ordem", "bandeira", "valor_estoque"], ascending=[True, True, False])
    return pd.DataFrame({
        "Lista": d["lista"].map(ROTULO_LISTA),
        "Bandeira": d["bandeira"],
        "Código do produto": d["cod_produto"],
        "Código de barras": d["cod_barras"],
        "Produto": d["produto"],
        "Departamento": d["departamento"],
        "Subgrupo": d["subgrupo"],
        "Comprador": d["comprador"],
        "Gerente": d["gerente"],
        "Itens no subgrupo": d["skus_no_subgrupo"],
        "Venda R$/mês": d["venda_media_mes"].round(0),
        "Venda R$/mês (mediana do subgrupo)": d["subgrupo_venda_mediana"].round(0),
        "Unid./mês": d["qtde_media_mes"].round(1),
        "Unid./mês (mediana do subgrupo)": d["subgrupo_qtde_mediana"].round(1),
        "Margem %": (d["margem_pct"] * 100).round(1),
        "Margem % (mediana do subgrupo)": (d["subgrupo_margem_mediana"] * 100).round(1),
        "Mercado": d["sinal_mercado"].map(ROTULO_MERCADO),
        "Lojas ativas": d["lojas_ativas"],
        "Estoque (un.)": d["estoque_total"].round(0),
        "Estoque (R$ a custo)": d["valor_estoque"].round(0),
    })


SKU_COLUNAS = [
    "chave_sku", "mes_referencia", "bandeira", "cod_produto", "cod_barras", "produto",
    "departamento", "grupo", "subgrupo", "comprador", "gerente",
    "lista", "quadrante", "prioridade", "sinal_mercado", "situacao_novo", "alerta_maturacao",
    "venda_media_mes", "qtde_media_mes", "margem_pct",
    "skus_no_subgrupo", "subgrupo_venda_mediana", "subgrupo_qtde_mediana",
    "subgrupo_margem_mediana",
    "primeira_venda", "lojas_ativas", "estoque_total", "valor_estoque", "motivo",
]

MENSAL_COLUNAS = {
    "entraram": "skus_que_entraram", "sairam": "skus_que_sairam",
    "venda_novos": "venda_dos_novos", "venda_perdida": "venda_mensal_perdida",
}

ETAPAS_FUNIL = [
    ("sortimento", "SKUs no sortimento",
     "Todos os SKUs analisados: ativos em alguma loja da bandeira e com venda no último ano."),
    ("novos_6m", "SKUs novos",
     "Fizeram a primeira venda nos últimos 6 meses. É o total das 4 etapas seguintes."),
    ("Em maturação", "Novos em maturação",
     "Menos de 90 dias desde a primeira venda. Ainda não são analisados: o item precisa de tempo "
     "para chegar às lojas e o cliente conhecer."),
    ("Em avaliação (poucos meses)", "Novos em avaliação",
     "Já passaram dos 90 dias, mas ainda têm menos de 3 meses de venda para avaliar. Também "
     "ainda não são analisados."),
    ("Boa performance", "Novos com boa performance",
     "Já são analisados e NÃO foram sugeridos para a D-LIST."),
    ("Sugestão de D-LIST", "Novos sugeridos para a D-LIST",
     "Já são analisados e estão entre os piores do subgrupo."),
    ("alertas", "Alertas (aviso, não é D-LIST)",
     "Já contados em maturação ou avaliação. Ainda não são analisados, mas desde que "
     "entraram estão entre os 25% piores do subgrupo em unidades e margem. O comprador deve "
     "acompanhar. Não é sugestão de D-LIST."),
]


def funil_explicado(historico: pd.DataFrame) -> pd.DataFrame:
    """A foto mensal do funil dos novos em linhas (uma por etapa), cada uma com a explicação."""
    linhas = []
    for _, foto in historico.iterrows():
        for ordem, (coluna, etapa, explicacao) in enumerate(ETAPAS_FUNIL, start=1):
            linhas.append({"mes": foto["mes"], "bandeira": foto["bandeira"], "ordem": ordem,
                           "etapa": etapa, "o_que_significa": explicacao,
                           "skus": int(foto[coluna])})
    return pd.DataFrame(linhas)


def gravar_arquivo_qlik(abas: dict[str, pd.DataFrame], data_geracao: pd.Timestamp) -> None:
    """Grava um Excel com uma aba por tabela, todas com a data de geração na primeira coluna,
    mais a aba `dicionario` (logo depois da primeira) explicando cada aba e coluna."""
    abas = {nome: tabela.copy() for nome, tabela in abas.items()}
    for tabela in abas.values():
        tabela.insert(0, "data_geracao", data_geracao.normalize())
    ordem = list(abas)
    abas["dicionario"] = tabela_dicionario(abas)
    ordem.insert(1, "dicionario")

    QLIK_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with pd.ExcelWriter(QLIK_PATH, engine="xlsxwriter",
                            datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as excel:
            for nome in ordem:
                tabela = abas[nome]
                tabela.to_excel(excel, sheet_name=nome, index=False)
                planilha = excel.sheets[nome]
                planilha.freeze_panes(1, 0)
                planilha.autofilter(0, 0, len(tabela), len(tabela.columns) - 1)
                if nome == "lista_para_decidir":
                    planilha.set_column(0, len(tabela.columns) - 1, 16)
                    planilha.set_column(5, 5, 42)  # produto
                if nome == "dicionario":
                    planilha.set_column(0, 1, 28)
                    planilha.set_column(2, 2, 120)
    except PermissionError as erro:
        raise SystemExit(f"Feche o {QLIK_PATH.name} (aberto no Excel) e rode de novo.") from erro


def main() -> None:
    hoje = pd.Timestamp.today()

    todas = remove_excluded_departments(load_all_sales())
    print(f"Vendas carregadas: {todas['mes_ref'].min():%m/%Y} a {todas['mes_ref'].max():%m/%Y}")

    # Entradas e saídas do sortimento: usa as vendas antes do filtro de "ativo", porque o
    # item que saiu já está bloqueado nas lojas
    mensal = base_mensal(filter_eligible(todas), hoje)

    # Só o que está ativo em alguma loja da bandeira: delistar é bloquear
    estoque = read_stock()
    todas = keep_active_products(todas, estoque)
    sales = filter_eligible(todas)

    maturidade = classify_maturity(sales, as_of=hoje)
    classificacao = classify_items(compute_metrics(sales, maturidade, as_of=hoje))

    mercado = normalize_market(load_data(MERCADO_PATH))
    mercado = rank_in_category(dedupe_market(mercado))
    classificacao = market_signal(attach_market_context(classificacao, mercado))
    classificacao = add_list(classificacao)
    colunas_estoque = ["lojas_ativas", "estoque_total", "lojas_com_estoque", "valor_estoque"]
    classificacao = classificacao.merge(stock_summary(estoque), on=["bandeira", "cod_produto"],
                                        how="left")
    classificacao[colunas_estoque] = classificacao[colunas_estoque].fillna(0)

    # Venda mensal de cada SKU (meses fechados): dá o histórico de cada item no Qlik
    vendas_mensais = keep_closed_months(sales, hoje).groupby(
        ["bandeira", "cod_produto", "mes_ref"], as_index=False
    )[["venda", "qtde", "margem"]].sum()
    classificacao = marcar_alertas(marcar_novos(classificacao, hoje), vendas_mensais)
    funil_novos = guardar_foto_mensal(resumo_novos(classificacao, hoje))

    classificacao.insert(0, "chave_sku", _chave_sku(classificacao))
    classificacao.insert(1, "mes_referencia", pd.Timestamp(hoje).normalize().replace(day=1)
                         - pd.DateOffset(months=1))
    vendas_mensais.insert(0, "chave_sku", _chave_sku(vendas_mensais))
    abas = {
        "lista_para_decidir": lista_legivel(classificacao),
        "skus": classificacao[SKU_COLUNAS],
        "movimento_mensal": mensal.rename(columns=MENSAL_COLUNAS),
        "funil_novos": funil_explicado(funil_novos),
        "vendas_mensais": vendas_mensais,
    }
    gravar_arquivo_qlik(abas, hoje)

    print(classificacao[classificacao["sugerido_dlist"]].groupby(["bandeira", "lista"]).size())
    print(f"Arquivo do Qlik: {QLIK_PATH}")


if __name__ == "__main__":
    main()
