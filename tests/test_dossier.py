import numpy as np
import pandas as pd
from openpyxl import load_workbook

from app.dossier import (
    decile,
    file_name,
    market_table,
    generate_dossiers,
    monthly_table,
    period_summary,
    subgroup_table,
    write_dossier,
)

HOJE = pd.Timestamp("2026-11-16")


def _linha(cod, venda, bandeira="Rede Top", quadrante="d_list", subgrupo="s", barras=None):
    return {
        "bandeira": bandeira, "cod_produto": cod, "cod_barras": barras or f"789{cod}",
        "produto": f"Produto {cod}", "departamento": "Mercearia", "grupo": "g",
        "subgrupo": subgrupo, "quadrante": quadrante,
        "venda_media_mes": venda, "qtde_media_mes": venda / 10, "margem_pct": 0.1 + venda / 1000,
        "venda": venda * 12, "margem": venda * 1.2, "meses_com_venda": 12, "curva": "A",
        "pct_venda": 0.1,
        "pct_unidades": 0.1, "pct_margem_pct": 0.1, "skus_no_subgrupo": 4,
        "mercado_categoria": "CAT", "mercado_ranking": 3, "mercado_itens_categoria": 4,
        "mercado_curva": "C", "sinal_mercado": "confirma", "mercado_crescimento": np.nan,
        "mercado_periodo": "ult 52 sem", "mercado_valor": 100.0, "mercado_valor_categoria": 1000.0,
        "mercado_preco_medio": 5.0, "pmv": 5.0, "valor_estoque": 0.0, "estoque_total": 0.0,
        "lojas_com_estoque": 0, "lojas_ativas": 3, "reentrada": False,
        "primeira_venda_confiavel": True, "primeira_venda": pd.Timestamp("2025-01-01"),
        "primeira_venda_historica": pd.Timestamp("2025-01-01"),
        "ultima_venda": pd.Timestamp("2026-10-01"), "inicio_avaliacao": pd.Timestamp("2025-04-01"),
        "meses_avaliados": 19, "meses_na_janela": 12, "subgrupo_venda_media": 250.0,
        "subgrupo_qtde_media": 14.0, "subgrupo_margem_pct": 0.27, "forca_sugestao": "forte",
        "prioridade": "alta",
    }


def _resultado():
    linhas = [_linha("1", 400.0), _linha("2", 300.0), _linha("3", 200.0), _linha("4", 100.0)]
    linhas.append(_linha("9", 50.0, subgrupo="outro"))
    linhas.append(_linha("5", 80.0, bandeira="Preceiro"))
    linhas.append(_linha("6", 70.0, quadrante="em_maturacao"))
    return pd.DataFrame(linhas)


def _mercado():
    return pd.DataFrame(
        {
            "bandeira": "Rede Top", "categoria": "CAT",
            "cod_barras": ["7891", "7892", "7894", "7000"],
            "item": ["a", "b", "c", "d"], "periodo": "ult 52 sem",
            "valor": [500.0, 300.0, 150.0, 50.0], "unidades": [50, 30, 15, 5],
            "preco_medio": 10.0, "itens_categoria": 4, "valor_categoria": 1000.0,
            "ranking": [1, 2, 3, 4], "participacao": [0.5, 0.3, 0.15, 0.05],
            "curva": ["A", "A", "B", "C"], "quartil": [1, 2, 3, 4], "crescimento": np.nan,
        }
    )


def _serie():
    meses = pd.date_range("2025-01-01", "2026-10-01", freq="MS")
    return pd.DataFrame(
        {"bandeira": "Rede Top", "cod_produto": "4", "mes_ref": meses, "venda": 10.0,
         "qtde": 2.0, "margem": 1.0}
    )


def test_decil_de_1_a_10_pela_posicao():
    r = decile(pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), 10)
    assert list(r) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    # 31 itens: a posição 28 cai no decil 10
    assert int(decile(pd.Series([28, 31]), 31).iloc[0]) == 10


def test_subgrupo_traz_so_comparaveis_ordenados_com_acumulado_e_o_item_marcado():
    resultado = _resultado()
    sku = resultado[(resultado["cod_produto"] == "4")].iloc[0]

    t = subgroup_table(resultado, sku)

    assert list(t["cod_produto"]) == ["1", "2", "3", "4"]  # sem Preceiro, outro subgrupo, maturação
    assert list(t["posicao"]) == [1, 2, 3, 4]
    assert list(t["decil"]) == [3, 5, 8, 10]
    assert abs(t["acumulado"].iloc[-1] - 1.0) < 1e-9
    assert abs(t["participacao"].iloc[0] - 0.4) < 1e-9
    assert list(t["e_este"]) == [False, False, False, True]


def test_mercado_marca_o_item_e_o_que_ja_esta_no_nosso_mix():
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]

    t = market_table(_mercado(), resultado, sku)

    assert list(t["e_este"]) == [False, False, True, False]
    assert list(t["no_nosso_mix"]) == [True, True, True, False]
    assert abs(t["acumulado"].iloc[-1] - 1.0) < 1e-9
    assert list(t["decil"]) == [3, 5, 8, 10]


def test_meses_que_entram_na_conta_respeitam_a_janela_e_a_maturacao():
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]

    t = monthly_table(_serie(), sku, HOJE)

    entram = t[t["entra"]]
    assert len(entram) == 12
    assert entram["mes_ref"].min() == pd.Timestamp("2025-11-01")
    assert entram["mes_ref"].max() == pd.Timestamp("2026-10-01")


def test_nome_do_arquivo_sem_caracteres_proibidos():
    sku = pd.Series({"cod_produto": "758990", "bandeira": "Rede Top",
                     "produto": "Requeijao Catupiry 410g Madeira / Cremoso"})

    assert file_name(sku) == "758990 - Requeijao Catupiry 410g Madeira Cremoso - Rede Top.xlsx"


def test_dossie_tem_as_abas_e_destaca_o_item(tmp_path):
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]

    caminho = write_dossier(sku, resultado, _serie(), _mercado(), tmp_path / "d.xlsx", HOJE)

    livro = load_workbook(caminho)
    assert livro.sheetnames == [
        "Resumo", "Conferência por período", "Subgrupo", "Mercado", "Vendas mensais", "Como ler",
    ]
    assert livro["Resumo"]["A1"].value == "4 - Produto 4"
    texto = " ".join(str(c.value) for linha in livro["Resumo"].iter_rows() for c in linha)
    assert "4º de 4 itens do subgrupo · decil 10 de 10 · curva A" in texto
    sub = livro["Subgrupo"]
    assert sub.max_row == 5
    assert sub.cell(5, 4).value == "Produto 4"
    assert sub.cell(5, 4).fill.fgColor.rgb.endswith("FFE699")
    assert sub.cell(2, 4).fill.fgColor.rgb != sub.cell(5, 4).fill.fgColor.rgb
    assert livro["Mercado"].max_row == 5


def test_dossie_de_item_que_nao_foi_julgado_explica_o_motivo_em_vez_de_quebrar(tmp_path):
    resultado = _resultado()
    nao_julgado = _linha("7", 90.0, quadrante="poucos_dados")
    nao_julgado.update(skus_no_subgrupo=np.nan, forca_sugestao="", prioridade="",
                       motivo="Poucos meses de venda avaliados: ainda não dá para julgar")
    resultado = pd.concat([resultado, pd.DataFrame([nao_julgado])], ignore_index=True)
    sku = resultado[resultado["cod_produto"] == "7"].iloc[0]

    caminho = write_dossier(sku, resultado, _serie(), _mercado(), tmp_path / "d.xlsx", HOJE)

    texto = " ".join(
        str(c.value) for linha in load_workbook(caminho)["Resumo"].iter_rows() for c in linha
    )
    assert "Poucos meses de venda avaliados" in texto
    assert "não entrou na comparação" in texto


def test_conferencia_por_periodo_separa_janela_ano_corrente_e_anos_anteriores():
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]
    meses = monthly_table(_serie(), sku, HOJE)

    p = period_summary(meses).set_index("periodo")

    janela = p.loc[[i for i in p.index if i.startswith("Janela")][0]]
    assert janela["meses_com_venda"] == 12 and janela["venda"] == 120.0
    corrente = p.loc[[i for i in p.index if i.startswith("Ano corrente")][0]]
    assert corrente["meses_com_venda"] == 10 and corrente["venda"] == 100.0  # jan a out/26
    assert abs(corrente["margem_pct"] - 0.1) < 1e-9
    assert p.loc["Ano 2025", "meses_com_venda"] == 12


def _regras(ws):
    """Intervalo -> lista de (tipo, formula) das regras de formatação condicional."""
    return {
        str(formato.sqref): [(r.type, tuple(r.formula)) for r in formato.rules]
        for formato in ws.conditional_formatting
    }


def test_formatacao_condicional_de_decil_curva_quadrante_e_separador(tmp_path):
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]

    caminho = write_dossier(sku, resultado, _serie(), _mercado(), tmp_path / "d.xlsx", HOJE)

    sub = _regras(load_workbook(caminho)["Subgrupo"])
    assert len(sub["B2:B5"]) == 10  # uma regra de cor para cada decil
    assert ("expression", ("$B3<>$B2",)) in sub["A3:Q5"]  # separa um decil do outro
    assert ("cellIs", ('"A"',)) in sub["C2:C5"]
    assert ("cellIs", ('"D-List"',)) in sub["Q2:Q5"]
    mercado = _regras(load_workbook(caminho)["Mercado"])
    assert ("cellIs", ('"sim"',)) in mercado["O2:O5"]


def test_mercado_mostra_o_subgrupo_nosso_dos_itens_que_temos():
    resultado = _resultado()
    sku = resultado[resultado["cod_produto"] == "4"].iloc[0]

    t = market_table(_mercado(), resultado, sku)

    assert list(t["subgrupo_nosso"]) == ["s", "s", "s", "-"]


def test_dossies_ficam_em_pasta_por_bandeira(tmp_path):
    resultado = _resultado()
    alvo = resultado[resultado["cod_produto"].isin(["4", "5"])]

    caminhos = generate_dossiers(alvo, resultado, _serie(), _mercado(), tmp_path, HOJE)

    assert caminhos[("Rede Top", "4")].parent == tmp_path / "Rede Top"
    assert caminhos[("Preceiro", "5")].parent == tmp_path / "Preceiro"
    assert all(c.exists() for c in caminhos.values())
