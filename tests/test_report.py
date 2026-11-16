import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from app.decisions import load_decisions
from app.import_decisions import import_decisions
from app.report import _eh_mes, free_path, pending_priorities, write_workbook


def _resultado():
    linhas = []
    casos = [
        ("Rede Top", "1", "forte"), ("Rede Top", "2", "forte"),
        ("Preceiro", "1", "forte"), ("Preceiro", "3", "media"),
    ]
    for bandeira, cod, forca in casos:
        linhas.append(
            {
                "bandeira": bandeira, "cod_produto": cod, "cod_barras": "789" + cod,
                "produto": f"Produto {cod}", "departamento": "Bebidas", "grupo": "g",
                "subgrupo": "s", "sugerido_dlist": True, "forca_sugestao": forca,
                "venda_media_mes": 100.0, "pct_venda": 0.1, "qtde_media_mes": 3.0,
                "pct_unidades": 0.1, "margem_pct": 0.05, "pct_margem_pct": 0.1,
                "meses_com_venda": 2, "meses_na_janela": 9, "skus_no_subgrupo": 20,
                "mercado_ranking": 90.0, "mercado_itens_categoria": 100,
                "mercado_categoria": "CERVEJA", "mercado_curva": "C",
                "sinal_mercado": "confirma", "mercado_crescimento": np.nan, "pmv": 5.0,
                "mercado_preco_medio": 5.0, "valor_estoque": 200.0, "estoque_total": 10.0,
                "lojas_com_estoque": 2, "reentrada": False, "primeira_venda_confiavel": True,
                "primeira_venda": pd.Timestamp("2025-03-01"),
                "primeira_venda_historica": pd.Timestamp("2025-03-01"),
                "ultima_venda": pd.Timestamp("2026-10-01"),
                "inicio_avaliacao": pd.Timestamp("2025-06-01"), "meses_avaliados": 16,
                "subgrupo_venda_media": 250.0, "subgrupo_qtde_media": 14.0,
                "subgrupo_margem_pct": 0.27, "lojas_ativas": 4,
                "mercado_periodo": "ult 52 sem - até s45 08/11/26", "mercado_valor": 9352.27,
                "mercado_valor_categoria": 14763.0,
            }
        )
    return pd.DataFrame(linhas)


def _serie():
    meses = pd.date_range("2025-11-01", periods=12, freq="MS")
    linhas = [
        {"bandeira": b, "cod_produto": c, "mes_ref": m, "venda": 10.0, "qtde": 1.0, "margem": 1.0}
        for b in ("Rede Top", "Preceiro")
        for c in ("1", "2", "3")
        for m in meses
    ]
    return pd.DataFrame(linhas)


def _sem_decisoes():
    return pd.DataFrame(columns=["bandeira", "cod_produto", "status"])


def _pacote(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    return write_workbook(listadas, _serie(), tmp_path / "r.xlsx")


def test_so_fortes_sem_decisao_ou_adiadas_entram_na_lista():
    decisoes = pd.DataFrame(
        {
            "bandeira": ["Rede Top", "Preceiro"],
            "cod_produto": ["1", "1"],
            "status": ["recusado", "adiado"],
        }
    )

    r = pending_priorities(_resultado(), decisoes)

    assert sorted(zip(r["bandeira"], r["cod_produto"])) == [("Preceiro", "1"), ("Rede Top", "2")]


def test_pacote_tem_abas_dropdown_e_justificativa_natural(tmp_path):
    livro = load_workbook(_pacote(tmp_path))
    ws = livro["Rede Top"]

    assert livro.sheetnames == ["Resumo", "Rede Top", "Preceiro", "Leia-me"]
    assert ws.max_row == 3
    cabecalho = [c.value for c in ws[1]]
    assert cabecalho[-3:] == ["Decisão", "Motivo da decisão", "Responsável"]
    assert "Aprovado" in ws.data_validations.dataValidation[0].formula1
    justificativa = ws.cell(2, cabecalho.index("Por que sugerimos") + 1).value
    assert "pior" in justificativa and "percentil" not in justificativa
    assert "Média de venda do produto: R$ 100" in ws.cell(2, cabecalho.index("Resumo") + 1).value
    assert "Média do subgrupo: R$ 250" in ws.cell(2, cabecalho.index("Resumo") + 1).value
    resumo = ws.cell(2, cabecalho.index("Resumo") + 1).value
    assert "Rank do mercado: 90º / 100" in resumo
    assert "Categoria do mercado: CERVEJA" in resumo
    assert "Período do mercado: ult 52 sem - até s45 08/11/26" in resumo
    assert "Faturamento do item no mercado: R$ 9.352" in resumo
    assert ws.cell(2, cabecalho.index("Faturamento no mercado") + 1).value == 9352.27
    assert "ult 52 sem" in livro["Resumo"]["A3"].value
    historia = ws.cell(2, cabecalho.index("História do produto") + 1).value
    assert "Item antigo: vende desde mar/25" in historia
    assert "Ativo em 4 de 23 lojas da Rede Top." in historia
    assert ws.cell(2, cabecalho.index("Perfil") + 1).value == "Antigo"
    assert sum(_eh_mes(c) for c in cabecalho) == 12


def _preencher(caminho, aba, linha, decisao, motivo=None, quem=None):
    livro = load_workbook(caminho)
    ws = livro[aba]
    cabecalho = [c.value for c in ws[1]]
    ws.cell(linha, cabecalho.index("Decisão") + 1, decisao)
    ws.cell(linha, cabecalho.index("Motivo da decisão") + 1, motivo)
    ws.cell(linha, cabecalho.index("Responsável") + 1, quem)
    livro.save(caminho)


def test_importa_decisoes_preenchidas(tmp_path):
    caminho = _pacote(tmp_path)
    _preencher(caminho, "Rede Top", 2, "Aprovado", quem="Ana")
    _preencher(caminho, "Preceiro", 2, "Recusado", "sazonal", "Bia")
    db = tmp_path / "d.db"

    assert import_decisions(caminho, db_path=db) == 2

    r = load_decisions(db).set_index(["bandeira", "cod_produto"])
    assert r.loc[("Rede Top", "1"), "status"] == "aprovado"
    assert r.loc[("Preceiro", "1"), "motivo"] == "sazonal"


def test_importacao_e_tudo_ou_nada_e_lista_os_erros(tmp_path):
    caminho = _pacote(tmp_path)
    _preencher(caminho, "Rede Top", 2, "Aprovado", quem="Ana")
    _preencher(caminho, "Preceiro", 2, "Recusado", None, "Bia")
    db = tmp_path / "d.db"

    with pytest.raises(ValueError, match="Preceiro, linha 2: recusar exige o Motivo"):
        import_decisions(caminho, db_path=db)

    assert load_decisions(db).empty


def test_free_path_usa_sufixo_quando_o_arquivo_esta_em_uso(tmp_path, monkeypatch):
    alvo = tmp_path / "r.xlsx"
    original = type(alvo).open

    def abrir(self, *args, **kwargs):
        if self == alvo:
            raise PermissionError
        return original(self, *args, **kwargs)

    monkeypatch.setattr(type(alvo), "open", abrir)

    assert free_path(alvo).name == "r_2.xlsx"
    assert free_path(tmp_path / "outro.xlsx").name == "outro.xlsx"
