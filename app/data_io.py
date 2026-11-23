import os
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


def temporario(destino: Path) -> Path:
    """Nome do arquivo temporário ao lado do destino: 'a.parquet' -> 'a.parquet.tmp'. Não termina
    em .parquet, então quem carrega '*.parquet' da pasta (o Qlik) nunca o pega pela metade."""
    return destino.with_name(destino.name + ".tmp")


def gravar_parquet(tabela: pd.DataFrame, destino: Path) -> None:
    """Grava em um arquivo temporário e troca no fim: quem estiver lendo o arquivo (a tela, o
    Qlik) nunca pega um parquet pela metade enquanto a análise roda."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    escrito = temporario(destino)
    tabela.to_parquet(escrito, index=False)
    os.replace(escrito, destino)
