from pathlib import Path

import pandas as pd


def load_data(path: Path) -> pd.DataFrame:
    """ Faz a leitura das bases de dados """
    return pd.read_parquet(path)


def save_data(df: pd.DataFrame, path: Path) -> None:
    """ Salva a base de dados """
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(path, index=False)
