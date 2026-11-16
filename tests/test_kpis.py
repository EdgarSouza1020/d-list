import pandas as pd

from app.kpis import scope_kpis

HOJE = pd.Timestamp("2026-11-16")


def _sku(cod, quadrante, venda, margem, estoque, primeira="2020-01-01", reentrada=False):
    return {
        "bandeira": "Rede Top", "cod_produto": cod, "quadrante": quadrante, "venda": venda,
        "margem": margem, "valor_estoque": estoque, "reentrada": reentrada,
        "primeira_venda_confiavel": True, "primeira_venda": pd.Timestamp(primeira),
    }


def _universo():
    return pd.DataFrame(
        [
            _sku("1", "estrela", 1000.0, 300.0, 100.0),
            _sku("2", "nicho", 500.0, 200.0, 50.0),
            _sku("3", "d_list", 200.0, 20.0, 0.0),
            _sku("4", "d_list", 100.0, 5.0, 40.0, primeira="2026-03-01"),
            _sku("5", "em_maturacao", 999.0, 99.0, 999.0),  # não conta: ainda não é avaliado
        ]
    )


def test_kpis_comparam_as_sugestoes_com_o_universo_avaliado():
    universo = _universo()
    listadas = universo[universo["cod_produto"].isin(["3", "4"])]

    k = scope_kpis(universo, listadas, HOJE)

    assert k["skus_avaliados"] == 4 and k["skus_no_quadrante_dlist"] == 2
    assert k["skus_para_decidir"] == 2 and k["pct_do_portfolio"] == 0.5
    assert k["venda_impactada"] == 300.0 and abs(k["pct_da_venda"] - 300 / 1800) < 1e-9
    assert k["margem_impactada"] == 25.0
    assert k["estoque_parado"] == 40.0 and abs(k["pct_do_estoque"] - 40 / 190) < 1e-9
    assert k["skus_sem_estoque"] == 1
    assert (k["skus_novos"], k["skus_voltaram"], k["skus_antigos"]) == (1, 0, 1)


def test_sem_sugestoes_os_percentuais_ficam_zerados_sem_dividir_por_zero():
    universo = _universo()

    k = scope_kpis(universo, universo.iloc[0:0], HOJE)

    assert k["skus_para_decidir"] == 0 and k["pct_da_venda"] == 0.0 and k["skus_novos"] == 0


def test_universo_vazio_nao_quebra():
    vazio = _universo().iloc[0:0]

    k = scope_kpis(vazio, vazio, HOJE)

    assert k["skus_avaliados"] == 0 and k["pct_do_portfolio"] == 0.0


def test_pareceres_contam_de_acordo_discordo_e_pendentes():
    universo = _universo()
    listadas = universo[universo["cod_produto"].isin(["3", "4"])]
    pareceres = pd.DataFrame(
        {"bandeira": ["Rede Top"], "cod_produto": ["3"], "parecer": ["discordo"]}
    )

    k = scope_kpis(universo, listadas, HOJE, pareceres)

    contagem = (k["pareceres_de_acordo"], k["pareceres_discordo"], k["pareceres_pendentes"])
    assert contagem == (0, 1, 1)
