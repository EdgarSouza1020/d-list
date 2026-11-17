"""A análise completa: lê as bases, classifica cada SKU e grava o resultado.

Roda por `python main.py` (ou pelo botão "Recalcular" da tela). Leva cerca de 2 minutos.
"""

from pathlib import Path

import pandas as pd

from app.classify import add_list, classify_items
from app.config import INPUT_DIR, MARKET_PATH, OUTPUT_DIR, RESULT_PATH, SERIES_PATH
from app.data_io import list_input_files, load_data, save_data
from app.market import (
    attach_market_context,
    dedupe_market,
    market_signal,
    normalize_market,
    rank_in_category,
)
from app.maturity import classify_maturity
from app.metrics import compute_metrics
from app.sales import (
    excluded_products, filter_eligible, keep_closed_months, normalize_sales,
    remove_excluded_departments,
)
from app.stock import keep_active_products, latest_stock, stock_summary


def load_all_sales() -> pd.DataFrame:
    """Vendas mensais: o parquet que o gestor gera (vendas.parquet) ou, na falta dele, os
    Excel por ano (2024.xlsx, 2025.xlsx...)."""
    parquet = INPUT_DIR / "vendas.parquet"
    if parquet.exists():
        return normalize_sales(load_data(parquet))
    arquivos = list_input_files(INPUT_DIR, "20??.xlsx")
    return pd.concat([normalize_sales(load_data(a)) for a in arquivos], ignore_index=True)


def _salvar_excel(tabela: pd.DataFrame, caminho: Path) -> None:
    """Grava a cópia em Excel para consulta. Se o arquivo estiver aberto, só avisa: o
    resultado que importa (parquet) já está salvo."""
    try:
        save_data(tabela, caminho)
    except PermissionError:
        print(f"Aviso: {caminho.name} está aberto no Excel e não foi atualizado.")


def main() -> None:
    hoje = pd.Timestamp.today()

    todas = load_all_sales()
    print(f"Vendas carregadas: {todas['mes_ref'].min():%m/%Y} a {todas['mes_ref'].max():%m/%Y}")

    todas = remove_excluded_departments(todas)
    # Só o que está ativo em alguma loja da bandeira: delistar é bloquear
    antes = todas["cod_produto"].nunique()
    estoque = latest_stock()
    todas = keep_active_products(todas, estoque)
    removidos = antes - todas["cod_produto"].nunique()
    print(f"Fora do sortimento (sem loja ativa) removidos: {removidos} SKUs")
    # Para conferir se a regra de código de barras deixou algo importante de fora
    _salvar_excel(excluded_products(todas), OUTPUT_DIR / "itens_excluidos.xlsx")

    sales = filter_eligible(todas)
    maturidade = classify_maturity(sales, as_of=hoje)
    classificacao = classify_items(compute_metrics(sales, maturidade, as_of=hoje))

    mercado = normalize_market(load_data(INPUT_DIR / "export.xlsx"))
    mercado = rank_in_category(dedupe_market(mercado))
    classificacao = market_signal(attach_market_context(classificacao, mercado))
    classificacao = add_list(classificacao)
    resumo_estoque = stock_summary(estoque)
    classificacao = classificacao.merge(resumo_estoque, on=["bandeira", "cod_produto"], how="left")
    colunas_estoque = ["lojas_ativas", "estoque_total", "lojas_com_estoque", "valor_estoque"]
    classificacao[colunas_estoque] = classificacao[colunas_estoque].fillna(0)

    # Série mensal de todos os SKUs elegíveis: alimenta os gráficos e os dossiês por produto
    serie = keep_closed_months(sales, hoje).groupby(
        ["bandeira", "cod_produto", "mes_ref"], as_index=False
    )[["venda", "qtde", "margem"]].sum()
    serie.to_parquet(SERIES_PATH, index=False)
    mercado.to_parquet(MARKET_PATH, index=False)
    classificacao.to_parquet(RESULT_PATH, index=False)  # lido pela tela e pelos relatórios

    print(classificacao.groupby(["bandeira", "quadrante"]).size())
    sugeridos = classificacao[classificacao["sugerido_dlist"]]
    print(sugeridos.groupby(["bandeira", "lista"]).size())
    _salvar_excel(classificacao, OUTPUT_DIR / "classificacao.xlsx")


if __name__ == "__main__":
    main()
