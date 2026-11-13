import pandas as pd

from app.stock import dead_products, drop_dead_products, stock_summary


def _estoque():
    return pd.DataFrame(
        {
            "idproduto": ["1", "1", "2", "2", "3"],
            "status_estoque": [
                "Bloqueado Sem Estoque",
                "Bloqueado Sem Estoque",
                "Bloqueado Sem Estoque",
                "Bloqueado Com Estoque",
                "Ativo Sem Estoque",
            ],
        }
    )


def test_dead_products_so_quem_esta_bloqueado_sem_estoque_em_todas_as_lojas():
    assert dead_products(_estoque()) == {"1"}


def test_drop_dead_products_mantem_quem_nao_esta_no_estoque():
    vendas = pd.DataFrame({"cod_produto": ["1", "2", "9"]})

    assert list(drop_dead_products(vendas, _estoque())["cod_produto"]) == ["2", "9"]


def test_stock_summary_soma_unidades_lojas_e_valor_so_de_quem_tem_estoque():
    estoque = pd.DataFrame(
        {
            "idproduto": ["1", "1", "1", "2"],
            "idunidade": ["007", "009", "010", "007"],
            "estoque": [10.0, 5.0, 0.0, 0.0],
            "custo_estoque": [2.0, 4.0, 3.0, 9.0],
        }
    )

    r = stock_summary(estoque).set_index("cod_produto")

    assert r.loc["1", "estoque_total"] == 15
    assert r.loc["1", "lojas_com_estoque"] == 2
    assert r.loc["1", "valor_estoque"] == 40
    assert "2" not in r.index
