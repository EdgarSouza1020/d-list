"""A análise completa: lê as bases, aplica a regra de negócio e grava o arquivo do Qlik.

Roda por `python main.py` e leva cerca de 2 minutos. O resultado é UM Excel
(`data/output/dlist_qlik.xlsx`) com tabelas planas; toda aba traz a coluna `data_geracao`.
Também grava os parquets que a tela (streamlit_app.py) lê.
"""

import pandas as pd

from app.classify import add_list, classify_items
from app.config import (
    INPUT_DIR, MARKET_PATH, MERCADO_PATH, QLIK_PATH, RESULT_PATH, SERIES_PATH,
)
from app.data_io import list_input_files, load_data
from app.market import (
    attach_market_context,
    dedupe_market,
    market_signal,
    normalize_market,
    rank_in_category,
)
from app.maturity import classify_maturity
from app.metrics import compute_metrics, variacao_anual
from app.novos import marcar_alertas, marcar_novos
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
        "Posição em venda no subgrupo": d["posicao_venda_subgrupo"],
        "Posição em margem % no subgrupo": d["posicao_margem_subgrupo"],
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
    "skus_no_subgrupo", "posicao_venda_subgrupo", "posicao_margem_subgrupo",
    "subgrupo_venda_mediana", "subgrupo_qtde_mediana", "subgrupo_margem_mediana",
    "primeira_venda", "lojas_ativas", "estoque_total", "valor_estoque", "motivo",
]

def gravar_arquivo_qlik(abas: dict[str, pd.DataFrame], data_geracao: pd.Timestamp) -> None:
    """Grava um Excel com uma aba por tabela, todas com a data de geração na primeira coluna."""
    QLIK_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with pd.ExcelWriter(QLIK_PATH, engine="xlsxwriter",
                            datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd") as excel:
            for nome, tabela in abas.items():
                tabela = tabela.copy()
                tabela.insert(0, "data_geracao", data_geracao.normalize())
                tabela.to_excel(excel, sheet_name=nome, index=False)
                planilha = excel.sheets[nome]
                planilha.freeze_panes(1, 0)
                planilha.autofilter(0, 0, len(tabela), len(tabela.columns) - 1)
                if nome == "lista_para_decidir":
                    planilha.set_column(0, len(tabela.columns) - 1, 16)
                    planilha.set_column(5, 5, 42)  # produto
    except PermissionError as erro:
        raise SystemExit(f"Feche o {QLIK_PATH.name} (aberto no Excel) e rode de novo.") from erro


def main() -> None:
    hoje = pd.Timestamp.today()

    todas = remove_excluded_departments(load_all_sales())
    print(f"Vendas carregadas: {todas['mes_ref'].min():%m/%Y} a {todas['mes_ref'].max():%m/%Y}")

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

    # O alerta dos itens novos compara o ritmo de venda desde a entrada
    vendas_mensais = keep_closed_months(sales, hoje).groupby(
        ["bandeira", "cod_produto", "mes_ref"], as_index=False
    )[["venda", "qtde", "margem"]].sum()
    classificacao = marcar_alertas(marcar_novos(classificacao, hoje), vendas_mensais)
    classificacao = classificacao.merge(
        variacao_anual(vendas_mensais, hoje), on=["bandeira", "cod_produto"], how="left"
    )

    classificacao.insert(0, "chave_sku", _chave_sku(classificacao))
    classificacao.insert(1, "mes_referencia", pd.Timestamp(hoje).normalize().replace(day=1)
                         - pd.DateOffset(months=1))
    # O que a tela lê (e que o Excel do Qlik resume)
    vendas_mensais.to_parquet(SERIES_PATH, index=False)
    mercado.to_parquet(MARKET_PATH, index=False)
    classificacao.to_parquet(RESULT_PATH, index=False)
    gravar_arquivo_qlik(
        {"lista_para_decidir": lista_legivel(classificacao), "skus": classificacao[SKU_COLUNAS]},
        hoje,
    )

    print(classificacao[classificacao["sugerido_dlist"]].groupby(["bandeira", "lista"]).size())
    print(f"Arquivo do Qlik: {QLIK_PATH}")


if __name__ == "__main__":
    main()
