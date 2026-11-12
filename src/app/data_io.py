from pathlib import Path

import pandas as pd


def load_data(path: Path) -> pd.DataFrame:
    """Le uma planilha Excel e devolve um DataFrame."""
    return pd.read_excel(path)


def save_data(df: pd.DataFrame, path: Path) -> None:
    """Salva um DataFrame em Excel, criando a pasta de destino se precisar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(path, index=False)
