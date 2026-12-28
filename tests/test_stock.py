import pandas as pd

from app.stock import keep_active_products, read_stock, stock_summary

# 007 e 009 são Rede Top; 015 é Preceiro
_ESTOQUE = pd.DataFrame(
    {
        "idproduto": ["1", "1", "2", "2", "3", "4", "5"],
        "idunidade": ["007", "009", "007", "015", "015", "007", "999"],
        "status": ["Bloqueado", "Bloqueado", "Bloqueado", "Ativo", "Ativo", "Bloqueado", "Ativo"],
        "estoque": [0.0, 1.0, 0.0, 0.0, 5.0, 0.0, 3.0],
        "custo_estoque": [2.0, 2.0, 2.0, 2.0, 4.0, 2.0, 2.0],
    }
)


def _vendas():
    return pd.DataFrame(
        {
            "bandeira": ["Rede Top", "Preceiro", "Rede Top", "Preceiro", "Rede Top", "Rede Top"],
            "cod_produto": ["1", "2", "2", "3", "4", "9"],
        }
    )


def test_so_fica_o_que_esta_ativo_em_loja_da_propria_bandeira():
    r = keep_active_products(_vendas(), _ESTOQUE)

    # "1" bloqueado em todas (mesmo com 1 unidade); "2" ativo só no Preceiro, então não vale
    # para a Rede Top; "3" ativo no Preceiro; "4" bloqueado; "9" nem aparece no estoque
    assert list(zip(r["bandeira"], r["cod_produto"])) == [("Preceiro", "2"), ("Preceiro", "3")]


def test_loja_fora_do_grupo_e_ignorada():
    vendas = pd.DataFrame({"bandeira": ["Rede Top"], "cod_produto": ["5"]})

    assert keep_active_products(vendas, _ESTOQUE).empty


def test_stock_summary_separa_por_bandeira_e_conta_lojas_ativas():
    estoque = pd.DataFrame(
        {
            "idproduto": ["1", "1", "1", "1"],
            "idunidade": ["007", "009", "010", "015"],
            "status": ["Ativo", "Ativo", "Bloqueado", "Ativo"],
            "estoque": [10.0, 5.0, 0.0, 2.0],
            "custo_estoque": [2.0, 4.0, 3.0, 10.0],
        }
    )

    r = stock_summary(estoque).set_index(["bandeira", "cod_produto"])

    rede = r.loc[("Rede Top", "1")]
    assert rede["estoque_total"] == 15 and rede["lojas_com_estoque"] == 2
    assert rede["valor_estoque"] == 40 and rede["lojas_ativas"] == 2
    assert r.loc[("Preceiro", "1"), "valor_estoque"] == 20


def test_stock_summary_produto_ativo_sem_estoque_aparece_com_zero():
    estoque = pd.DataFrame(
        {
            "idproduto": ["2"], "idunidade": ["007"], "status": ["Ativo"],
            "estoque": [0.0], "custo_estoque": [9.0],
        }
    )

    r = stock_summary(estoque).iloc[0]

    assert r["lojas_ativas"] == 1 and r["valor_estoque"] == 0


def test_read_stock_padroniza_colunas_converte_a_data_e_mantem_so_lojas_do_grupo(tmp_path):
    bruto = pd.DataFrame({
        "%IdProduto": ["1", "2"], "IdUnidade": ["007", "999"], "Status": ["Ativo", "Ativo"],
        "data": [46338, 46338],
    })
    caminho = tmp_path / "estoque.parquet"
    bruto.to_parquet(caminho)

    r = read_stock(caminho)

    assert list(r["idproduto"]) == ["1"]
    assert r.loc[0, "data"] == pd.Timestamp("2026-11-12")


def test_read_stock_usa_o_excel_mais_novo_com_status_do_parquet(tmp_path):
    pd.DataFrame({
        "%IdProduto": ["1", "2", "3"], "IdUnidade": ["007", "007", "007"],
        "Status": ["Ativo", "Ativo", "Bloqueado"], "Estoque": [5.0, 5.0, 0.0],
        "Custo Estoque": [1.0, 1.0, 1.0], "data": [46338, 46338, 46338],
    }).to_parquet(tmp_path / "estoque.parquet")
    pd.DataFrame({
        "Data": [pd.Timestamp("2026-12-27")] * 2,
        "Unidade Resumo": ["007 - Bela Vista", "007 - Bela Vista"],
        "Cód. Produto": [1, 4], "Produto": ["a", "d"],
        "Qtde. Estoque": [10, 2], "Custo Estoque R$": [50, 8],
    }).to_excel(tmp_path / "estoque_27-12.xlsx", index=False)

    r = read_stock(tmp_path / "estoque.parquet").set_index("idproduto")

    assert r.loc["1", "estoque"] == 10 and r.loc["1", "custo_estoque"] == 5
    assert r.loc["2", "estoque"] == 0 and r.loc["2", "status"] == "Ativo"  # fora do Excel: zero
    assert r.loc["3", "status"] == "Bloqueado"
    assert r.loc["4", "status"] == "Ativo"  # só no Excel: entra como ativo
    assert (r["data"] == pd.Timestamp("2026-12-27")).all()


def test_read_stock_ignora_excel_mais_antigo_que_o_parquet(tmp_path):
    pd.DataFrame({
        "%IdProduto": ["1"], "IdUnidade": ["007"], "Status": ["Ativo"], "Estoque": [5.0],
        "Custo Estoque": [1.0], "data": [46400],
    }).to_parquet(tmp_path / "estoque.parquet")
    pd.DataFrame({
        "Data": [pd.Timestamp("2026-12-27")], "Unidade Resumo": ["007 - Bela Vista"],
        "Cód. Produto": [1], "Produto": ["a"], "Qtde. Estoque": [10], "Custo Estoque R$": [50],
    }).to_excel(tmp_path / "estoque_27-12.xlsx", index=False)

    assert read_stock(tmp_path / "estoque.parquet").loc[0, "estoque"] == 5


def test_stock_summary_conta_lojas_ativas_sem_estoque():
    estoque = pd.DataFrame({
        "idproduto": ["1", "1", "1"], "idunidade": ["007", "009", "010"],
        "status": ["Ativo", "Ativo", "Bloqueado"], "estoque": [0.0, 5.0, 0.0],
        "custo_estoque": 1.0,
    })

    r = stock_summary(estoque).iloc[0]

    assert r["lojas_ativas"] == 2 and r["lojas_ativas_sem_estoque"] == 1
