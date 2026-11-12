import pandas as pd


def read_parquet(caminho: str) -> pd.DataFrame:
    """Faz a leitura da base parquet"""
    return pd.read_parquet(caminho)
