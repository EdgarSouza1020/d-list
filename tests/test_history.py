import pandas as pd
import pytest

from app.history import ingest_snapshot


def _fonte(tmp_path, datas):
    df = pd.DataFrame(
        {
            "%IdProduto": ["1", "2", "3"],
            "%IdUnidade": ["007", "002", "411"],  # 002 nao e loja do grupo
            "%Data": datas,
            "Quantidade Venda": [1.0, 2.0, 3.0],
        }
    )
    caminho = tmp_path / "fonte.parquet"
    df.to_parquet(caminho)
    return caminho


def test_ingest_mantem_so_lojas_do_grupo_e_nomeia_pela_data(tmp_path):
    fonte = _fonte(tmp_path, [46338, 46338, 46338])

    destino = ingest_snapshot(fonte, "venda", history_dir=tmp_path / "hist")

    assert destino.name == "2026-11-12.parquet"
    resultado = pd.read_parquet(destino)
    assert sorted(resultado["idunidade"]) == ["007", "411"]


def test_ingest_repetido_nao_duplica(tmp_path):
    fonte = _fonte(tmp_path, [46338, 46338, 46338])

    ingest_snapshot(fonte, "venda", history_dir=tmp_path / "hist")
    destino = ingest_snapshot(fonte, "venda", history_dir=tmp_path / "hist")

    assert len(pd.read_parquet(destino)) == 2
    assert len(list((tmp_path / "hist" / "venda").glob("*.parquet"))) == 1


def test_ingest_recusa_arquivo_com_mais_de_uma_data(tmp_path):
    fonte = _fonte(tmp_path, [46337, 46338, 46338])

    with pytest.raises(ValueError):
        ingest_snapshot(fonte, "venda", history_dir=tmp_path / "hist")
