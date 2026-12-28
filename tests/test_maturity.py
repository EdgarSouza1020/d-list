import pandas as pd
import pytest

from app.maturity import EM_MATURACAO, MADURO, classify_maturity
from app.data_io import list_input_files
from app.sales import (
    excluded_products, filter_eligible, keep_closed_months, normalize_sales,
    remove_excluded_buyers, remove_excluded_departments,
)


def test_acougue_flv_e_almoxarifado_saem_da_analise():
    vendas = pd.DataFrame({"departamento": [
        "Acougue", "Flv", "FLV", "Almoxarifado", "ALMOXARIFADO", "Bazar", "Bebidas"]})

    restantes = remove_excluded_departments(vendas)

    assert list(restantes["departamento"]) == ["Bazar", "Bebidas"]


def test_compradores_fora_do_escopo_saem_da_analise():
    vendas = pd.DataFrame({"comprador": [
        "Flávio H. M. Oliveira - Inf Sabor", "Gabriel Arthur - Pad. Ind.", "SONEMAR LOTTI",
        "Gabriel Figurski", "Sem informação"]})

    restantes = remove_excluded_buyers(vendas)

    assert list(restantes["comprador"]) == ["Gabriel Figurski", "Sem informação"]

# Hoje = 12/11/2026. O último mês fechado é outubro/2026.
HOJE = pd.Timestamp("2026-11-12")
INICIO_BASE = "2024-01-01"


def _vendas(*linhas):
    """Cada linha: (bandeira, cod_produto, 'AAAA-MM', qtde)."""
    return pd.DataFrame(
        [
            {
                "bandeira": bandeira,
                "cod_produto": cod,
                "mes_ref": pd.Timestamp(mes + "-01"),
                "qtde": qtde,
            }
            for bandeira, cod, mes, qtde in linhas
        ]
    )


def _estado(primeira_venda: str) -> str:
    # A linha de 2024-01 só existe para a base "começar" em janeiro de 2024
    vendas = _vendas(
        ("Rede Top", "base", "2024-01", 1),
        ("Rede Top", "x", primeira_venda, 10),
    )
    resultado = classify_maturity(vendas, HOJE, history_start=INICIO_BASE)
    return resultado.loc[resultado["cod_produto"] == "x", "estado"].iloc[0]


@pytest.mark.parametrize(
    "primeira_venda, esperado",
    [
        ("2026-10", EM_MATURACAO),  # 1 mês atrás
        ("2026-09", EM_MATURACAO),  # 2 meses atrás
        ("2026-08", EM_MATURACAO),  # avaliação começa em nov, mês ainda aberto
        ("2026-07", MADURO),  # passou dos 90 dias (avaliação começa em out): já é analisado
        ("2026-06", MADURO),
        ("2026-05", MADURO),
        ("2025-01", MADURO),
    ],
)
def test_estado_conforme_mes_da_primeira_venda(primeira_venda, esperado):
    assert _estado(primeira_venda) == esperado


def test_avaliacao_comeca_tres_meses_depois_da_primeira_venda():
    vendas = _vendas(("Rede Top", "x", "2025-07", 5))

    resultado = classify_maturity(vendas, HOJE, history_start="2024-01-01")

    assert resultado["inicio_avaliacao"].iloc[0] == pd.Timestamp("2025-10-01")


def test_primeira_venda_ignora_meses_sem_venda():
    vendas = _vendas(
        ("Rede Top", "x", "2026-01", 0),  # sem venda, não conta
        ("Rede Top", "x", "2026-02", -3),  # devolução, não conta
        ("Rede Top", "x", "2026-04", 8),
    )

    resultado = classify_maturity(vendas, HOJE, history_start="2024-01-01")

    assert resultado["primeira_venda"].iloc[0] == pd.Timestamp("2026-04-01")


def test_bandeiras_sao_avaliadas_separadamente():
    vendas = _vendas(
        ("Rede Top", "x", "2025-01", 5),
        ("Preceiro", "x", "2026-10", 5),
    )

    resultado = classify_maturity(vendas, HOJE, history_start="2024-01-01").set_index("bandeira")

    assert resultado.loc["Rede Top", "estado"] == MADURO
    assert resultado.loc["Preceiro", "estado"] == EM_MATURACAO


def test_primeira_venda_no_inicio_da_base_nao_e_confiavel():
    # Venda em jan/2024 = primeiro mês da base: pode ser um item antigo
    vendas = _vendas(("Rede Top", "x", "2024-01", 5))

    resultado = classify_maturity(vendas, HOJE)

    assert not resultado["primeira_venda_confiavel"].iloc[0]
    assert resultado["estado"].iloc[0] == MADURO


def test_normalize_sales_converte_mes_em_texto_para_data():
    bruto = pd.DataFrame(
        {
            "Ano": [2025, 2026],
            "Mês": ["jul", " SET "],
            "Cód. Produto": [371742, 5],
            "Cód. Barras": [204729, 7891000100103],
            "Qtde. Venda": [1.0, 2.0],
            "Venda R$": [10.0, 20.0],
            "Sub-Grupo": ["A", "B"],
        }
    )

    resultado = normalize_sales(bruto)

    assert list(resultado["mes_ref"]) == [pd.Timestamp("2025-07-01"), pd.Timestamp("2026-09-01")]
    assert list(resultado["cod_produto"]) == ["371742", "5"]
    assert {"qtde", "venda", "subgrupo"} <= set(resultado.columns)


def test_normalize_sales_recusa_mes_desconhecido():
    bruto = pd.DataFrame({"Ano": [2025], "Mês": ["xyz"], "Cód. Produto": [1], "Cód. Barras": [1]})

    with pytest.raises(ValueError):
        normalize_sales(bruto)


def test_filter_eligible_mantem_codigos_de_8_a_13_digitos_e_remove_pesaveis():
    vendas = pd.DataFrame(
        {
            "cod_produto": ["ok", "curto", "fracionado", "balanca", "prefixo2", "ean8", "upc"],
            "cod_barras": [
                "7891000100103",
                "204729",
                "7891000100104",
                "9000007141608",
                "2112345678917",
                "78936683",  # EAN-8 (Heineken): o zero à esquerda se perdeu no Excel
                "70847022015",  # UPC (Monster)
            ],
            "qtde": [3.0, 5.0, 2.5, 4.0, 1.0, 7.0, 6.0],
            "departamento": "Bebidas",
            "produto": "Item",
        }
    )

    resultado = filter_eligible(vendas)

    assert list(resultado["cod_produto"]) == ["ok", "ean8", "upc"]


def test_filter_eligible_mantem_mercearia_doce_bazar_e_barras_liberado_menos_vale_gas():
    vendas = pd.DataFrame(
        {
            "cod_produto": ["doce", "bazar", "gas", "liberado", "outro"],
            "cod_barras": ["123", "456", "789", "4918455", "321"],
            "qtde": [1.0, 1.0, 1.0, 1.0, 1.0],
            "departamento": ["Mercearia Doce", "Bazar", "Bazar", "Perfumaria", "Perfumaria"],
            "produto": ["Bala", "Pilha", "Retirada Vale Gás Cozinha 13kg", "Loção", "Loção"],
        }
    )

    resultado = filter_eligible(vendas)

    assert list(resultado["cod_produto"]) == ["doce", "bazar", "liberado"]


def test_filter_eligible_remove_o_produto_inteiro_se_algum_mes_for_fracionado():
    vendas = pd.DataFrame(
        {
            "cod_produto": ["x", "x"],
            "cod_barras": ["7891000100103", "7891000100103"],
            "qtde": [3.0, 2.5],
            "departamento": "Bebidas",
            "produto": "Item",
        }
    )

    assert filter_eligible(vendas).empty


def test_normalize_sales_descarta_o_pmv_da_base():
    bruto = pd.DataFrame(
        {
            "Ano": [2024],
            "Mês": ["jan"],
            "Cód. Produto": [1],
            "Cód. Barras": [7891000100103],
            "PMV 2024": ["-"],
        }
    )

    assert "pmv" not in " ".join(normalize_sales(bruto).columns)


def test_keep_closed_months_remove_o_mes_em_andamento():
    vendas = _vendas(
        ("Rede Top", "x", "2026-09", 1),
        ("Rede Top", "x", "2026-10", 1),
        ("Rede Top", "x", "2026-11", 1),  # mês em andamento
    )

    resultado = keep_closed_months(vendas, pd.Timestamp("2026-11-13"))

    assert list(resultado["mes_ref"].dt.month) == [9, 10]


def test_list_input_files_ignora_arquivos_temporarios_do_excel(tmp_path):
    for nome in ["2024.xlsx", "2025.xlsx", "~$2025.xlsx", "export.xlsx"]:
        (tmp_path / nome).write_text("x")

    arquivos = list_input_files(tmp_path, "20??.xlsx")

    assert [a.name for a in arquivos] == ["2024.xlsx", "2025.xlsx"]


def _estado_reentrada(*meses):
    vendas = _vendas(("Rede Top", "base", "2024-01", 1), *[("Rede Top", "x", m, 5) for m in meses])
    resultado = classify_maturity(vendas, HOJE, history_start=INICIO_BASE)
    return resultado[resultado["cod_produto"] == "x"].iloc[0]


def test_produto_que_saiu_do_mix_e_voltou_e_novo_de_novo():
    # Vendeu em 2024, ficou 2 anos fora e voltou em ago/2026
    linha = _estado_reentrada("2024-03", "2026-08")

    assert linha["primeira_venda"] == pd.Timestamp("2026-08-01")
    assert linha["primeira_venda_historica"] == pd.Timestamp("2024-03-01")
    assert linha["reentrada"]
    assert linha["estado"] == EM_MATURACAO


def test_ruptura_curta_nao_zera_a_contagem():
    # 3 meses sem vender (ruptura) não é saída do mix
    linha = _estado_reentrada("2026-01", "2026-02", "2026-06")

    assert linha["primeira_venda"] == pd.Timestamp("2026-01-01")
    assert not linha["reentrada"]


@pytest.mark.parametrize("segunda_venda, reentrada", [("2025-07", False), ("2025-08", True)])
def test_limite_do_intervalo_para_reentrada(segunda_venda, reentrada):
    # Entre jan/2025 e jul/2025 há 5 meses sem venda; até ago/2025, 6 meses
    linha = _estado_reentrada("2025-01", segunda_venda)

    assert linha["reentrada"] == reentrada


def test_excluded_products_explica_o_motivo_e_ordena_por_venda():
    vendas = pd.DataFrame(
        {
            "cod_produto": ["ok", "interno", "pesavel"],
            "cod_barras": ["7891000100103", "204729", "7891000100104"],
            "produto": ["a", "b", "c"],
            "departamento": ["d"] * 3,
            "grupo": ["g"] * 3,
            "subgrupo": ["s"] * 3,
            "qtde": [1.0, 2.0, 2.5],
            "venda": [100.0, 50.0, 900.0],
            "mes_ref": pd.Timestamp("2026-01-01"),
        }
    )

    resultado = excluded_products(vendas)

    assert list(resultado["cod_produto"]) == ["pesavel", "interno"]
    assert "venda fracionada" in resultado["motivo"].iloc[0]
    assert "menos de 8 dígitos" in resultado["motivo"].iloc[1]


def test_normalize_sales_traz_gerente_e_comprador_e_trata_traco_como_sem_informacao():
    bruto = pd.DataFrame(
        {
            "Ano": [2026, 2026, 2026],
            "Mês": ["jan", "jan", "jan"],
            "Gerente Comercial(Comprador)": ["Ana Souza", "-", None],
            "Comprador": [" Bia Lima ", "Carlos", "-"],
            "Cód. Produto": [1, 2, 3],
            "Cód. Barras": [7891000100103, 7891000100104, 7891000100105],
        }
    )

    r = normalize_sales(bruto)

    assert list(r["gerente"]) == ["Ana Souza", "Sem informação", "Sem informação"]
    assert list(r["comprador"]) == ["Bia Lima", "Carlos", "Sem informação"]


def test_normalize_sales_aceita_o_mes_como_numero():
    bruto = pd.DataFrame(
        {
            "Ano": [2026, 2026],
            "Mês": [1, "11"],
            "Cód. Produto": [1, 2],
            "Cód. Barras": [7891000100103, 7891000100104],
        }
    )

    r = normalize_sales(bruto)

    assert list(r["mes_ref"]) == [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-11-01")]
