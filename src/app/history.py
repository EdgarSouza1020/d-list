"""Guarda uma foto por dia dos arquivos diarios, que sao sobrescritos na origem."""

from pathlib import Path

import pandas as pd

from app import config

ARQUIVOS_DIARIOS = {
    "estoque": "fato_produto_unidade_estoque.parquet",
    "venda": "fato_venda_diaria.parquet",
}


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Padroniza os nomes das colunas: '%IdProduto' vira 'idproduto', 'Status Estoque' vira
    'status_estoque'."""
    df = df.copy()
    df.columns = [col.lstrip("%").strip().lower().replace(" ", "_") for col in df.columns]
    return df


def excel_serial_to_date(serial: pd.Series) -> pd.Series:
    """Converte o numero de data do Excel (ex.: 46338) em data."""
    return pd.to_datetime("1899-12-30") + pd.to_timedelta(serial, unit="D")


def prepare_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza as colunas, converte a data e mantem so as lojas do grupo."""
    df = normalize_columns(df)
    df["data"] = excel_serial_to_date(df["data"])
    return df[df["idunidade"].isin(config.LOJAS_GRUPO)].reset_index(drop=True)


def ingest_snapshot(source: Path, dataset: str, history_dir: Path = config.HISTORY_DIR) -> Path:
    """Copia a foto do dia para history_dir/<dataset>/<AAAA-MM-DD>.parquet.

    O nome do arquivo usa a data que esta DENTRO do arquivo, nao o relogio. Rodar duas vezes
    com o mesmo arquivo apenas reescreve o mesmo dia, sem duplicar.
    """
    df = prepare_snapshot(pd.read_parquet(source))

    dias = df["data"].unique()
    if len(dias) != 1:
        raise ValueError(f"{source.name}: esperava 1 data, encontrei {len(dias)}")

    destino = history_dir / dataset / f"{pd.Timestamp(dias[0]).date()}.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(destino, index=False)
    return destino


def main() -> None:
    for dataset, nome in ARQUIVOS_DIARIOS.items():
        destino = ingest_snapshot(config.INPUT_DIR / nome, dataset)
        print(f"{dataset}: salvo em {destino}")


if __name__ == "__main__":
    main()
