import pandas as pd

from app.analise import ETAPAS_FUNIL, lista_legivel, funil_explicado
from app.dicionario import ABAS, COLUNAS


def test_lista_legivel_traz_so_sugeridos_em_portugues_e_na_ordem_certa():
    df = pd.DataFrame({
        "sugerido_dlist": [True, True, False], "lista": ["revisar", "principal", ""],
        "bandeira": "Rede Top", "cod_barras": "1", "produto": ["a", "b", "c"],
        "departamento": "d", "subgrupo": "s", "comprador": "c", "gerente": "g",
        "cod_produto": "9", "skus_no_subgrupo": 5, "venda_media_mes": 100.4,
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
        "venda_media_mes": 1.0, "subgrupo_venda_mediana": 1.0, "qtde_media_mes": 1.0,
        "subgrupo_qtde_mediana": 1.0, "margem_pct": 0.1, "subgrupo_margem_mediana": 0.1,
        "sinal_mercado": "neutro", "lojas_ativas": 1, "estoque_total": 1, "valor_estoque": 1.0,
    })

    assert lista_legivel(df).loc[0, "Código do produto"] == "123"


def test_funil_explicado_tem_uma_linha_por_etapa_com_explicacao():
    foto = pd.DataFrame([{
        "mes": pd.Timestamp("2026-10-01"), "bandeira": "Total", "sortimento": 10, "novos_6m": 4,
        "alertas": 1, "Em maturação": 2, "Em avaliação (poucos meses)": 1,
        "Boa performance": 1, "Sugestão de D-LIST": 0,
    }])

    r = funil_explicado(foto)

    assert len(r) == len(ETAPAS_FUNIL)
    assert r.loc[r["etapa"] == "Novos em maturação", "skus"].iloc[0] == 2
    assert (r["o_que_significa"].str.len() > 20).all()


def test_todas_as_abas_e_colunas_do_arquivo_estao_no_dicionario():
    from app import analise  # pylint: disable=import-outside-toplevel

    colunas_do_arquivo = (
        set(analise.SKU_COLUNAS) | set(analise.MENSAL_COLUNAS.values())
        | {"mes", "bandeira", "departamento", "grupo", "subgrupo", "comprador", "gerente",
           "venda_total", "saida_confirmada", "ordem", "etapa", "o_que_significa", "skus",
           "mes_ref", "venda", "qtde", "margem", "chave_sku", "cod_produto", "data_geracao"}
    )

    assert colunas_do_arquivo <= set(COLUNAS)
    assert {"lista_para_decidir", "skus", "movimento_mensal", "funil_novos",
            "vendas_mensais"} == set(ABAS)
