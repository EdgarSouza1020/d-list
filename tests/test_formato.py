import io
import pandas as pd

from app.dossie import tabela_mercado, tabela_subgrupo
from app.formato import (
    brl, cor_decil, estilo_subgrupo, estilo_tabela_mercado, inteiro, para_excel, percentual,
    periodo_interno, periodo_mercado,
)
from tests.test_dossie import _resultado


def test_numeros_no_padrao_brasileiro():
    assert inteiro(1234567) == "1.234.567"
    assert brl(1234.6) == "R$ 1.235"
    assert brl(1234.5, 2) == "R$ 1.234,50"
    assert percentual(0.1234) == "12,3%"
    assert percentual(-0.05, sinal=True) == "-5,0%"
    assert brl(float("nan")) == "-"


def test_decil_1_fica_verde_e_10_fica_vermelho():
    assert "#63be7b" in cor_decil(1)
    assert "#f8696b" in cor_decil(10)
    assert cor_decil(float("nan")) == ""


def _html_subgrupo():
    r = _resultado()
    for coluna in ("venda", "venda_mediana_mes", "subgrupo_venda_mediana_mes", "qtde_mediana_mes",
                   "subgrupo_qtde_mediana_mes", "mercado_crescimento"):
        r[coluna] = 1.0
    r["meses_com_venda"] = 12.0
    r["qtde"] = 5.0
    r["margem_pct"] = 0.2
    r["subgrupo_margem_pct"] = 0.25
    r["var_venda_pct"] = -0.1
    r["curva"] = "A"
    r["produto"] = "p"
    r["mercado_categoria"] = "cat"
    sub = tabela_subgrupo(r, r.iloc[2])
    return estilo_subgrupo(sub, "nov/25 a out/26").to_html()


def test_tabela_do_subgrupo_destaca_o_item_e_formata_meses_como_inteiro():
    html = _html_subgrupo()

    assert "#ffe699" in html  # o item em análise
    assert "12.000000" not in html


def test_tabela_do_mercado_monta_sem_erro():
    mercado = pd.DataFrame({
        "bandeira": "Rede Top", "categoria": "cat", "cod_barras": ["1", "9"],
        "item": ["x", "y"], "ranking": [1, 2], "curva": ["A", "C"], "valor": [10.0, 1.0],
        "unidades": [5.0, 1.0], "preco_medio": [2.0, 1.0], "crescimento": [0.1, None],
    })
    sku = pd.Series({"bandeira": "Rede Top", "mercado_categoria": "cat", "cod_barras": "1"})

    html = estilo_tabela_mercado(tabela_mercado(mercado, _resultado(), sku)).to_html()

    assert "sim" in html and "não" in html


def test_periodos_do_ano_movel_e_do_ano_anterior():
    p = periodo_interno(pd.Timestamp("2026-10-01"))

    assert p["ano_movel"] == "nov/2025 a out/2026"
    assert p["ano_anterior"] == "nov/2024 a out/2025"
    assert p["ano_movel_curto"] == "nov/25 a out/26"


def test_periodo_do_mercado_em_portugues():
    assert periodo_mercado("ult 52 sem - até s45 08/11/26") == (
        "últimas 52 semanas, até a semana 45 (08/11/26)"
    )
    assert periodo_mercado("outro formato") == "outro formato"
    assert periodo_mercado(float("nan")) == "-"


def test_tabela_do_subgrupo_traz_qtde_margem_e_as_duas_variacoes():
    html = _html_subgrupo()

    for coluna in ("Qtde. total vendida", "Margem % total", "Margem % do subgrupo",
                   "Var. % da nossa venda", "Var. % do mercado"):
        assert coluna in html


def test_cabecalhos_do_subgrupo_trazem_o_periodo():
    html = _html_subgrupo()

    assert html.count("ano móvel nov/25 a out/26") >= 6


def test_excel_para_conferencia_tem_os_dados():
    dados = pd.read_excel(io.BytesIO(para_excel(pd.DataFrame({"a": [1, 2]}))))

    assert list(dados["a"]) == [1, 2]
