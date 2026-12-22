import pandas as pd
import pytest

from app.maturity import EM_MATURACAO, classify_maturity
from app.metrics import compute_metrics, variacao_anual

HOJE = pd.Timestamp("2026-11-13")  # último mês fechado: outubro/2026
# Vendas contínuas de jan/2025 a out/2026: a avaliação começa em abr/2025, antes da janela
CONTINUAS = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]


def _vendas(cod, meses, venda=100.0, qtde=10.0, margem=20.0):
    return pd.DataFrame(
        {
            "bandeira": "Rede Top",
            "cod_produto": cod,
            "cod_barras": "7891000100103",
            "produto": f"produto {cod}",
            "departamento": "d",
            "grupo": "g",
            "subgrupo": "s",
            "mes_ref": [pd.Timestamp(m + "-01") for m in meses],
            "qtde": qtde,
            "venda": venda,
            "margem": margem,
        }
    )


def _metricas(*blocos):
    vendas = pd.concat(blocos, ignore_index=True)
    maturidade = classify_maturity(vendas, HOJE, history_start="2024-01-01")
    return compute_metrics(vendas, maturidade, HOJE).set_index("cod_produto")


def test_media_mensal_margem_pct_e_pmv():
    m = _metricas(_vendas("x", CONTINUAS))

    linha = m.loc["x"]
    assert linha["meses_com_venda"] == 12
    assert linha["venda_media_mes"] == pytest.approx(100.0)
    assert linha["margem_pct"] == pytest.approx(0.20)
    assert linha["pmv"] == pytest.approx(10.0)


def test_percentual_da_venda_em_oferta_soma_o_periodo_e_nao_tira_media_de_percentuais():
    vendas = _vendas("x", CONTINUAS)
    vendas["venda_oferta"] = [0.0] * 20 + [100.0, 100.0]  # só nos 2 últimos meses: 200 de 1200

    m = _metricas(vendas)

    assert m.loc["x", "pct_venda_oferta"] == pytest.approx(200 / 1200)


def test_sem_coluna_de_oferta_o_percentual_fica_vazio():
    m = _metricas(_vendas("x", CONTINUAS))

    assert pd.isna(m.loc["x", "pct_venda_oferta"])


def test_ruptura_nao_derruba_a_media():
    # Na janela (nov/25 a out/26) vendeu só 8 meses; houve ruptura de 4 meses (jan a abr/26)
    meses = [m for m in CONTINUAS if not "2026-01" <= m <= "2026-04"]
    m = _metricas(_vendas("x", meses))

    assert m.loc["x", "venda_media_mes"] == pytest.approx(100.0)
    assert m.loc["x", "meses_com_venda"] == 8


def test_mes_em_andamento_nao_entra_nas_metricas():
    aberto = _vendas("x", ["2026-11"], venda=99999.0)
    m = _metricas(_vendas("x", CONTINUAS), aberto)

    assert m.loc["x", "venda"] == pytest.approx(1200.0)


def test_quem_parou_de_vender_antes_da_janela_nao_aparece():
    m = _metricas(_vendas("antigo", ["2024-02", "2024-03"]), _vendas("ativo", CONTINUAS))

    assert list(m.index) == ["ativo"]


def test_item_em_maturacao_aparece_sem_metricas():
    m = _metricas(_vendas("novo", ["2026-10"]))

    assert m.loc["novo", "estado"] == EM_MATURACAO
    assert m.loc["novo", "venda"] == 0


def test_mediana_mensal_ignora_um_mes_atipico():
    # 11 meses de 100 e um mês de 10.000: a média dispara, a mediana não
    atipico = _vendas("x", CONTINUAS[-12:-1])
    pico = _vendas("x", [CONTINUAS[-1]], venda=10000.0, qtde=1000.0, margem=2000.0)
    m = _metricas(atipico, pico)

    assert m.loc["x", "venda_media_mes"] > 900
    assert m.loc["x", "venda_mediana_mes"] == pytest.approx(100.0)
    assert m.loc["x", "qtde_mediana_mes"] == pytest.approx(10.0)


def test_variacao_do_ano_movel_contra_o_ano_anterior():
    # Ano anterior (nov/24 a out/25): 12 x 100. Ano móvel (nov/25 a out/26): 12 x 150
    meses = [f"2024-{m:02d}" for m in (11, 12)] + [f"2025-{m:02d}" for m in range(1, 11)]
    antigo = _vendas("x", meses, venda=100.0)
    atual = _vendas("x", CONTINUAS[-12:], venda=150.0)
    novo = _vendas("n", CONTINUAS[-3:], venda=50.0)  # sem ano anterior: variação vazia

    r = variacao_anual(pd.concat([antigo, atual, novo]), HOJE).set_index("cod_produto")

    assert r.loc["x", "venda_ano_movel"] == 1800.0
    assert r.loc["x", "venda_ano_anterior"] == 1200.0
    assert r.loc["x", "var_venda_pct"] == pytest.approx(0.5)
    assert pd.isna(r.loc["n", "var_venda_pct"])
