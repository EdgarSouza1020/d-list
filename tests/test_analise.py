import pandas as pd

from app.analise import lista_legivel


def test_lista_legivel_traz_so_sugeridos_em_portugues_e_na_ordem_certa():
    df = pd.DataFrame({
        "sugerido_dlist": [True, True, False], "lista": ["revisar", "principal", ""],
        "bandeira": "Rede Top", "cod_barras": "1", "produto": ["a", "b", "c"],
        "departamento": "d", "subgrupo": "s", "comprador": "c", "gerente": "g",
        "cod_produto": "9", "skus_no_subgrupo": 5, "posicao_venda_subgrupo": 4,
        "posicao_margem_subgrupo": 5, "venda_media_mes": 100.4,
        "subgrupo_venda_mediana": 200.0,
        "qtde_media_mes": 3.0, "subgrupo_qtde_mediana": 6.0, "margem_pct": 0.123,
        "subgrupo_margem_mediana": 0.2, "sinal_mercado": ["contesta", "confirma", "neutro"],
        "lojas_ativas": 4, "estoque_total": 10, "valor_estoque": 50.0,
    })

    r = lista_legivel(df)

    assert list(r["Produto"]) == ["b", "a"]  # principal antes de revisar
    assert list(r["Mercado"]) == ["Também é fraco no mercado", "Vende bem no mercado"]
    assert r.loc[r.index[0], "Margem %"] == 12.3


def test_lista_legivel_tem_o_codigo_do_produto():
    df = pd.DataFrame({
        "sugerido_dlist": [True], "lista": ["principal"], "bandeira": "Rede Top",
        "cod_produto": "123", "cod_barras": "1", "produto": "a", "departamento": "d",
        "subgrupo": "s", "comprador": "c", "gerente": "g", "skus_no_subgrupo": 5,
        "posicao_venda_subgrupo": 4, "posicao_margem_subgrupo": 5,
        "venda_media_mes": 1.0, "subgrupo_venda_mediana": 1.0, "qtde_media_mes": 1.0,
        "subgrupo_qtde_mediana": 1.0, "margem_pct": 0.1, "subgrupo_margem_mediana": 0.1,
        "sinal_mercado": "neutro", "lojas_ativas": 1, "estoque_total": 1, "valor_estoque": 1.0,
    })

    assert lista_legivel(df).loc[0, "Código do produto"] == "123"


def test_lista_legivel_traz_a_posicao_no_subgrupo():
    df = pd.DataFrame({
        "sugerido_dlist": [True], "lista": ["principal"], "bandeira": "Rede Top",
        "cod_produto": "1", "cod_barras": "1", "produto": "a", "departamento": "d",
        "subgrupo": "s", "comprador": "c", "gerente": "g", "skus_no_subgrupo": 29,
        "posicao_venda_subgrupo": 25, "posicao_margem_subgrupo": 27,
        "venda_media_mes": 1.0, "subgrupo_venda_mediana": 1.0, "qtde_media_mes": 1.0,
        "subgrupo_qtde_mediana": 1.0, "margem_pct": 0.1, "subgrupo_margem_mediana": 0.1,
        "sinal_mercado": "neutro", "lojas_ativas": 1, "estoque_total": 1, "valor_estoque": 1.0,
    })

    r = lista_legivel(df).iloc[0]

    assert (r["Itens no subgrupo"], r["Posição em venda no subgrupo"]) == (29, 25)
    assert r["Posição em margem % no subgrupo"] == 27
