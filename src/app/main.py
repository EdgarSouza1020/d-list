import app.config
import app.transform


def main():
    df_estoque = app.transform.read_parquet(app.config.INPUT_DIR / "fato_produto_unidade_estoque.parquet")
    df_vendas = app.transform.read_parquet(app.config.INPUT_DIR / "fato_venda_diaria.parquet")

    print(df_estoque)


if __name__ == "__main__":
    main()
