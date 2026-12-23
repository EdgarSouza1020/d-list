import pandas as pd

import pytest

from app.sales import check_sales_are_current, normalize_sales


def _base():
    return pd.DataFrame({
        "Ano": [2026], "Mês": ["jan"], "Bandeira": ["Rede Top"],
        "Gerente Comercial(Departamento)": ["Ana"], "Comprador": ["Bia"],
        "Departamento": ["d"], "Grupo": ["g"], "Sub-Grupo": ["s"], "Cód. Produto": [10],
        "Cód. Barras": ["0789"], "Produto": ["p"], "Qtde. Venda": [5.0],
        "Qtde. Venda Oferta": [2.0], "Venda R$": [100.0], "Venda R$ Oferta": [40.0],
        "% Venda Oferta": [0.4], "Margem R$": [20.0], "Margem R$ Oferta": [5.0],
        "% Margem Oferta": [0.125],
    })


def test_normalize_traz_venda_em_oferta_e_descarta_os_percentuais_da_base():
    r = normalize_sales(_base())

    assert r.loc[0, "venda_oferta"] == 40.0  # "Venda R$ Oferta", e não "% Venda Oferta"
    assert not any(coluna.startswith("%") for coluna in r.columns)
    assert "margem_oferta" not in r.columns


def test_normalize_aceita_o_gerente_por_departamento():
    r = normalize_sales(_base())

    assert r.loc[0, "gerente"] == "Ana"
    assert r.loc[0, "mes_ref"] == pd.Timestamp("2026-01-01")

def test_vendas_ate_o_ultimo_mes_fechado_passam():
    vendas = pd.DataFrame({"mes_ref": [pd.Timestamp("2026-10-01"), pd.Timestamp("2026-11-01")]})

    check_sales_are_current(vendas, pd.Timestamp("2026-12-10"))  # não levanta


def test_vendas_atrasadas_param_a_analise_com_mensagem_clara():
    vendas = pd.DataFrame({"mes_ref": [pd.Timestamp("2026-09-01"), pd.Timestamp("2026-10-01")]})

    with pytest.raises(SystemExit) as erro:
        check_sales_are_current(vendas, pd.Timestamp("2026-12-10"))

    assert "10/2026" in str(erro.value) and "11/2026" in str(erro.value)
