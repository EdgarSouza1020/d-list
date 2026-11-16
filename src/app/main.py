import pandas as pd

from app.classify import add_strength, classify_items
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
from app.stock import keep_active_products, latest_stock, stock_summary
from app.sales import excluded_products, filter_eligible, keep_closed_months, normalize_sales


def main() -> None:
    hoje = pd.Timestamp.today()

    # Um arquivo por ano (2024.xlsx, 2025.xlsx, ...); depois será o parquet do gestor
    arquivos = list_input_files(INPUT_DIR, "20??.xlsx")
    todas = pd.concat([normalize_sales(load_data(a)) for a in arquivos], ignore_index=True)

    # Para conferir se a regra de código de barras deixou algo importante de fora
    antes = todas["cod_produto"].nunique()
    estoque = latest_stock()
    todas = keep_active_products(todas, estoque)
    removidos = antes - todas["cod_produto"].nunique()
    print(f"Fora do sortimento (sem loja ativa) removidos: {removidos} SKUs")
    save_data(excluded_products(todas), OUTPUT_DIR / "itens_excluidos.xlsx")

    sales = filter_eligible(todas)
    maturidade = classify_maturity(sales, as_of=hoje)
    classificacao = classify_items(compute_metrics(sales, maturidade, as_of=hoje))

    mercado = normalize_market(load_data(INPUT_DIR / "export.xlsx"))
    mercado = rank_in_category(dedupe_market(mercado))
    classificacao = market_signal(attach_market_context(classificacao, mercado))
    classificacao = add_strength(classificacao)
    resumo_estoque = stock_summary(estoque)
    classificacao = classificacao.merge(resumo_estoque, on=["bandeira", "cod_produto"], how="left")
    colunas_estoque = ["lojas_ativas", "estoque_total", "lojas_com_estoque", "valor_estoque"]
    classificacao[colunas_estoque] = classificacao[colunas_estoque].fillna(0)

    # Séries mensais só dos candidatos (fortes e médios), para os gráficos do app
    candidatos = classificacao.loc[
        classificacao["forca_sugestao"].isin(["forte", "media"]), ["bandeira", "cod_produto"]
    ]
    serie = keep_closed_months(sales, hoje).merge(candidatos, on=["bandeira", "cod_produto"])
    serie = serie.groupby(["bandeira", "cod_produto", "mes_ref"], as_index=False)[
        ["venda", "qtde", "margem"]
    ].sum()
    serie.to_parquet(SERIES_PATH, index=False)
    mercado.to_parquet(MARKET_PATH, index=False)

    print(classificacao.groupby(["bandeira", "quadrante"]).size())
    sugeridos = classificacao[classificacao["sugerido_dlist"]]
    print(sugeridos.groupby(["bandeira", "forca_sugestao"]).size())
    classificacao.to_parquet(RESULT_PATH, index=False)  # lido pelo app Streamlit
    save_data(classificacao, OUTPUT_DIR / "classificacao.xlsx")


if __name__ == "__main__":
    main()
