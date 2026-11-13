import pandas as pd

from app.classify import add_strength, classify_items
from app.config import INPUT_DIR, OUTPUT_DIR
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
from app.sales import excluded_products, filter_eligible, normalize_sales


def main() -> None:
    hoje = pd.Timestamp.today()

    # Um arquivo por ano (2024.xlsx, 2025.xlsx, ...); depois será o parquet do gestor
    arquivos = list_input_files(INPUT_DIR, "20??.xlsx")
    todas = pd.concat([normalize_sales(load_data(a)) for a in arquivos], ignore_index=True)

    # Para conferir se a regra de código de barras deixou algo importante de fora
    save_data(excluded_products(todas), OUTPUT_DIR / "itens_excluidos.xlsx")

    sales = filter_eligible(todas)
    maturidade = classify_maturity(sales, as_of=hoje)
    classificacao = classify_items(compute_metrics(sales, maturidade, as_of=hoje))

    mercado = normalize_market(load_data(INPUT_DIR / "export.xlsx"))
    mercado = rank_in_category(dedupe_market(mercado))
    classificacao = market_signal(attach_market_context(classificacao, mercado))
    classificacao = add_strength(classificacao)

    print(classificacao.groupby(["bandeira", "quadrante"]).size())
    sugeridos = classificacao[classificacao["sugerido_dlist"]]
    print(sugeridos.groupby(["bandeira", "forca_sugestao"]).size())
    save_data(classificacao, OUTPUT_DIR / "classificacao.xlsx")


if __name__ == "__main__":
    main()
