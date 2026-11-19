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


def _serie_do_item():
    return pd.DataFrame({
        "bandeira": ["Rede Top"] * 3 + ["Preceiro"],
        "cod_produto": "a",
        "mes_ref": pd.to_datetime(["2026-10-01", "2026-08-01", "2024-01-01", "2026-10-01"]),
        "venda": [200.0, 100.0, 999.0, 5000.0], "qtde": [10.0, 5.0, 9.0, 9.0],
        "margem": [40.0, 10.0, 9.0, 9.0],
    })


def test_ultimos_12_meses_do_item_com_zero_nos_meses_sem_venda():
    t = tabela_meses(_serie_do_item(), pd.Series({"bandeira": "Rede Top", "cod_produto": "a"}),
                     pd.Timestamp("2026-10-01"), ultimos=12)

    assert len(t) == 12
    assert t["mes_ref"].iloc[0] == pd.Timestamp("2025-11-01")  # janela de 12 meses
    assert t["mes_ref"].iloc[-1] == pd.Timestamp("2026-10-01")
    assert t["venda"].sum() == 300.0  # nem o mês de 2024, nem a outra bandeira
    outubro, setembro = t.iloc[-1], t.iloc[-2]
    assert (outubro["margem_pct"], outubro["pmv"]) == (0.2, 20.0)
    assert setembro["venda"] == 0 and pd.isna(setembro["margem_pct"])


def test_historico_completo_vai_do_primeiro_mes_do_item_ate_o_ultimo_fechado():
    t = tabela_meses(_serie_do_item(), pd.Series({"bandeira": "Rede Top", "cod_produto": "a"}),
                     pd.Timestamp("2026-10-01"))

    assert t["mes_ref"].iloc[0] == pd.Timestamp("2024-01-01")
    assert t["mes_ref"].iloc[-1] == pd.Timestamp("2026-10-01")
    assert len(t) == 34  # jan/2024 a out/2026, sem pular meses
    assert t["venda"].sum() == 1299.0


def test_item_sem_registro_nao_tem_historico():
    t = tabela_meses(_serie_do_item(), pd.Series({"bandeira": "Rede Top", "cod_produto": "x"}),
                     pd.Timestamp("2026-10-01"))

    assert t.empty
