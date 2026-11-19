import pandas as pd

from app.data_io import gravar_parquet
from app.qlik import (
    SKU_COLUNAS, lista_legivel, tabela_mercado, tabela_periodos, tabela_skus,
    tabela_vendas_mensais,
)


def _classificacao():
    """Dois itens da Rede Top: um sugerido (principal) e um não sugerido."""
    colunas = {coluna: [1, 2] for coluna in SKU_COLUNAS}
    df = pd.DataFrame(colunas)
    df["bandeira"] = "Rede Top"
    df["cod_produto"] = ["10", "20"]
    df["cod_barras"] = ["111", "222"]
    df["chave_sku"] = ["Rede Top|10", "Rede Top|20"]
    df["subgrupo"] = "Whisky"
    df["performance_mercado"] = ["Boa performance no mercado", "Baixa performance no mercado"]
    df["mercado_curva"] = ["A", "C"]
    df["mercado_valor"] = [1234.4, 99.0]
    df["sugerido_dlist"] = [True, False]
    df["produto"] = ["a", "b"]
    df["curva"] = ["C", "A"]
    return df


def test_lista_legivel_traz_so_sugeridos_na_ordem_e_com_as_medidas_da_tela():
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


def test_skus_tem_todas_as_colunas_com_nomes_claros():
    df = _classificacao()

    r = tabela_skus(df)

    for coluna in ("venda_ano_movel", "qtde_ano_movel", "margem_pct_ano_movel", "preco_medio",
                   "var_venda_pct", "var_mercado_pct", "curva_abc", "price_index",
                   "decil_venda_subgrupo", "subgrupo_venda_mediana_mes"):
        assert coluna in r.columns
    assert len(r) == 2


def test_mercado_marca_quem_esta_no_nosso_mix_e_liga_com_skus():
    df = _classificacao()
    mercado = pd.DataFrame({
        "bandeira": "Rede Top", "categoria": "cat", "cod_barras": ["111", "999", "222"],
        "item": ["x", "y", "z"], "periodo": "p", "ranking": [1, 2, 3], "itens_categoria": 3,
        "curva": ["A", "B", "C"], "valor": [30.0, 20.0, 10.0], "unidades": 1.0,
        "preco_medio": 1.0, "crescimento": 0.1, "participacao": 0.5,
    })

    r = tabela_mercado(mercado, df)

    assert list(r["no_nosso_mix"]) == ["sim", "não", "sim"]
    assert list(r["chave_sku"].fillna("-")) == ["Rede Top|10", "-", "Rede Top|20"]
    assert list(r["decil"]) == [4, 7, 10]
    assert "faturamento" in r.columns and "var_mercado_pct" in r.columns


def test_vendas_mensais_ganham_a_chave_para_ligar_com_skus():
    v = pd.DataFrame({"bandeira": ["Rede Top"], "cod_produto": ["10"],
                      "mes_ref": [pd.Timestamp("2026-10-01")], "venda": [1.0], "qtde": [1.0],
                      "margem": [0.1]})

    assert tabela_vendas_mensais(v).loc[0, "chave_sku"] == "Rede Top|10"


def test_periodos_descrevem_o_ano_movel_e_o_mercado():
    r = tabela_periodos(pd.Timestamp("2026-10-01"), "ult 52 sem - até s45 08/11/26").iloc[0]

    assert r["ano_movel"] == "nov/2025 a out/2026"
    assert r["ano_anterior"] == "nov/2024 a out/2025"
    assert r["mercado_periodo"] == "últimas 52 semanas, até a semana 45 (08/11/26)"


def test_parquet_e_gravado_de_uma_vez_e_sem_deixar_temporario(tmp_path):
    destino = tmp_path / "resultado.parquet"
    gravar_parquet(pd.DataFrame({"a": [1]}), destino)
    gravar_parquet(pd.DataFrame({"a": [1, 2]}), destino)  # trocar um arquivo que já existe

    assert list(pd.read_parquet(destino)["a"]) == [1, 2]
    assert [p.name for p in tmp_path.iterdir()] == ["resultado.parquet"]
