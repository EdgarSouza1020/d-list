from pathlib import Path
import pandas as pd


def load_data(path: Path) -> pd.DataFrame:
    """ Faz a leitura das bases de dados (.xlsx ou .parquet) """
    if path.suffix == ".xlsx":
        return pd.read_excel(path)
    return pd.read_parquet(path)


def list_input_files(directory: Path, pattern: str) -> list[Path]:
    """ Lista os arquivos que seguem o padrão, ignorando os temporários do Excel (~$) """
    return sorted(p for p in directory.glob(pattern) if not p.name.startswith("~$"))


def save_data(df: pd.DataFrame, path: Path) -> None:
    """ Salva a base de dados """
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(path, index=False)
