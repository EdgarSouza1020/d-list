import pandas as pd
import pytest

from app.dossie import decil, tabela_mercado, tabela_meses, tabela_subgrupo


def _resultado():
    return pd.DataFrame({
        "bandeira": ["Rede Top"] * 5 + ["Preceiro"],
        "grupo": "g", "subgrupo": ["s"] * 4 + ["outro", "s"],
        "cod_produto": ["a", "b", "c", "d", "e", "f"],
        "cod_barras": ["1", "2", "3", "4", "5", "1"],
        "quadrante": ["estrela", "nicho", "d_list", "em_maturacao", "estrela", "estrela"],
        "venda_media_mes": [300.0, 200.0, 100.0, 0.0, 50.0, 999.0],
        "pmv": [12.0, 10.0, 8.0, 0.0, 5.0, 1.0],
        "mercado_preco_medio": [10.0, 10.0, 0.0, None, 5.0, 1.0],
    })


def test_decil_1_e_o_melhor_e_10_o_pior():
    assert list(decil(pd.Series(range(1, 11)), 10)) == list(range(1, 11))
    assert list(decil(pd.Series([1, 5, 10, 20]), 20)) == [1, 3, 5, 10]


def test_subgrupo_traz_so_comparaveis_da_mesma_bandeira_na_ordem_de_venda():
    r = _resultado()

    t = tabela_subgrupo(r, r.iloc[2])

    # fora: o em_maturacao, o de outro subgrupo e o de outra bandeira
    assert list(t["cod_produto"]) == ["a", "b", "c"]
    assert list(t["posicao"]) == [1, 2, 3]
    assert list(t["e_este"]) == [False, False, True]
    assert list(t["decil"]) == [4, 7, 10]


def test_price_index_compara_nosso_preco_com_o_do_mercado():
    r = _resultado()

    t = tabela_subgrupo(r, r.iloc[0]).set_index("cod_produto")

    assert t.loc["a", "price_index"] == pytest.approx(120.0)
    assert pd.isna(t.loc["c", "price_index"])  # mercado sem preço


def test_mercado_marca_quem_esta_no_nosso_mix_e_o_subgrupo():
    mercado = pd.DataFrame({
        "bandeira": "Rede Top", "categoria": "cat",
        "cod_barras": ["1", "9", "3"], "item": ["x", "y", "z"], "ranking": [1, 2, 3],
    })
    sku = pd.Series({"bandeira": "Rede Top", "mercado_categoria": "cat", "cod_barras": "3"})

    t = tabela_mercado(mercado, _resultado(), sku)

    assert list(t["mix"]) == ["sim", "não", "sim"]
    assert list(t["subgrupo_nosso"]) == ["s", "", "s"]
    assert list(t["e_este"]) == [False, False, True]


def test_meses_do_item_com_margem_e_preco():
    serie = pd.DataFrame({
        "bandeira": "Rede Top", "cod_produto": "a",
        "mes_ref": pd.to_datetime(["2026-02-01", "2026-01-01"]),
        "venda": [200.0, 100.0], "qtde": [10.0, 5.0], "margem": [40.0, 10.0],
    })

    t = tabela_meses(serie, pd.Series({"bandeira": "Rede Top", "cod_produto": "a"}))

    assert list(t["margem_pct"]) == [0.10, 0.20]
    assert list(t["pmv"]) == [20.0, 20.0]
