import pandas as pd

from app.lista import gravar_excel, lista_legivel
from tests.test_qlik import _classificacao


def test_lista_legivel_traz_so_sugeridos_e_com_as_medidas_da_tela():
    df = _classificacao()
    df["posicao_venda_subgrupo"] = [25, 2]
    df["skus_no_subgrupo"] = [29, 29]

    r = lista_legivel(df)

    assert list(r["Produto"]) == ["a"]
    assert r.loc[r.index[0], "Código do produto"] == "10"
    primeira = r.iloc[0]
    assert (primeira["Itens no subgrupo"], primeira["Posição em venda no subgrupo"]) == (29, 25)
    assert primeira["Mercado"] == "Boa performance no mercado | Curva A"
    assert primeira["Faturamento do item no mercado – 52 semanas (R$)"] == 1234
    assert "Lista" not in r.columns
    assert "Mediana venda R$/mês (subgrupo)" in r.columns


def test_gravar_excel_cria_o_arquivo_sem_deixar_temporario(tmp_path):
    destino = tmp_path / "saida" / "lista.xlsx"

    gravar_excel(pd.DataFrame({"Produto": ["a", "b"]}), destino)

    assert list(pd.read_excel(destino)["Produto"]) == ["a", "b"]
    assert [p.name for p in destino.parent.iterdir()] == ["lista.xlsx"]
