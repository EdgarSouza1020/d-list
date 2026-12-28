import pandas as pd

from app.lista import gravar_excel, lista_legivel


def _classificacao():
    """Dois itens da Rede Top: um sugerido para a D-LIST e um não sugerido."""
    colunas = [
        "cod_barras", "departamento", "subgrupo", "comprador", "gerente", "skus_no_subgrupo",
        "posicao_venda_subgrupo", "decil_venda_subgrupo", "venda_mediana_mes",
        "subgrupo_venda_mediana_mes", "qtde_mediana_mes", "subgrupo_qtde_mediana_mes",
        "margem_pct", "subgrupo_margem_pct", "pmv", "mercado_preco_medio", "price_index",
        "pct_venda_oferta", "mercado_pct_oferta", "lojas_ativas", "estoque_total", "valor_estoque",
    ]
    df = pd.DataFrame({coluna: [1, 2] for coluna in colunas})
    df["bandeira"] = "Rede Top"
    df["cod_produto"] = ["10", "20"]
    df["produto"] = ["a", "b"]
    df["curva"] = ["C", "A"]
    df["performance_mercado"] = ["Boa performance no mercado", "Baixa performance no mercado"]
    df["mercado_curva"] = ["A", "C"]
    df["mercado_valor"] = [1234.4, 99.0]
    df["sugerido_dlist"] = [True, False]
    return df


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
    novas = {"PMV nosso (R$)", "PMV mercado (R$)", "Índice de preço",
             "% Venda em oferta (nosso)", "% Venda em oferta (mercado)"}
    assert novas <= set(r.columns)


def test_gravar_excel_cria_o_arquivo_sem_deixar_temporario(tmp_path):
    destino = tmp_path / "saida" / "lista.xlsx"

    gravar_excel(pd.DataFrame({"Produto": ["a", "b"]}), destino)

    assert list(pd.read_excel(destino)["Produto"]) == ["a", "b"]
    assert [p.name for p in destino.parent.iterdir()] == ["lista.xlsx"]
