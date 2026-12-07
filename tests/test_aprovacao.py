import pandas as pd
from openpyxl import load_workbook

from app.aprovacao import (
    APROVADO, PENDENTE, REJEITADO, andamento, aprovados, gravar_planilha, ler_decisoes, situacao,
)

MES = pd.Timestamp("2026-12-10")


def _classificacao():
    itens = [("Rede Top", "1", "Ana", 300.0), ("Rede Top", "2", "Ana", 200.0),
             ("Preceiro", "3", "Bia", 100.0), ("Rede Top", "4", "Ana", 999.0)]
    return pd.DataFrame({
        "bandeira": [i[0] for i in itens], "cod_produto": [i[1] for i in itens],
        "comprador": [i[2] for i in itens], "valor_estoque": [i[3] for i in itens],
        "produto": [f"Produto {i[1]}" for i in itens], "subgrupo": "Sub", "gerente": "Gerente",
        "performance_mercado": "Boa performance no mercado", "mercado_curva": "A",
        "sugerido_dlist": [True, True, True, False],
    })


def _responder(arquivo, respostas):
    """Preenche as colunas I (comprador) e J (gerente) como a pessoa faria no Excel."""
    livro = load_workbook(arquivo)
    ws = livro["Itens"]
    for linha, (comprador, gerente) in respostas.items():
        ws.cell(linha, 9).value = comprador
        ws.cell(linha, 10).value = gerente
    livro.save(arquivo)


def test_situacao_so_aprova_com_os_dois_e_rejeita_com_um_rejeitar():
    assert situacao("Aprovar", "Aprovar") == APROVADO
    assert situacao("Aprovar", "Rejeitar") == REJEITADO
    assert situacao("Rejeitar", "") == REJEITADO
    assert situacao("Aprovar", "") == PENDENTE
    assert situacao("", "") == PENDENTE


def test_planilha_traz_so_os_sugeridos_do_maior_para_o_menor_estoque(tmp_path):
    arquivo = gravar_planilha(_classificacao(), MES, tmp_path)

    assert arquivo.name == "D-LIST 2026-12 - Aprovação.xlsx"
    ws = load_workbook(arquivo)["Itens"]
    assert [ws.cell(r, 2).value for r in (3, 4, 5, 6)] == ["1", "2", "3", None]
    assert ws.cell(2, 9).value == "Decisão do comprador"


def test_planilha_do_mes_nunca_e_sobrescrita(tmp_path):
    arquivo = gravar_planilha(_classificacao(), MES, tmp_path)
    _responder(arquivo, {3: ("Aprovar", "Aprovar")})

    de_novo = gravar_planilha(_classificacao(), MES, tmp_path)

    assert de_novo is None
    assert ler_decisoes(tmp_path).loc[0, "situacao"] == APROVADO


def test_so_e_aprovado_quem_os_dois_aprovaram(tmp_path):
    arquivo = gravar_planilha(_classificacao(), MES, tmp_path)
    _responder(arquivo, {3: ("Aprovar", "Aprovar"), 4: ("Aprovar", "Rejeitar"),
                         5: ("Aprovar", None)})

    decisoes = ler_decisoes(tmp_path)

    assert list(decisoes["situacao"]) == [APROVADO, REJEITADO, PENDENTE]
    assert list(aprovados(decisoes)["cod_produto"]) == ["1"]


def test_pasta_vazia_nao_tem_decisoes(tmp_path):
    assert ler_decisoes(tmp_path).empty


def test_andamento_conta_respostas_por_comprador(tmp_path):
    arquivo = gravar_planilha(_classificacao(), MES, tmp_path)
    _responder(arquivo, {3: ("Aprovar", "Aprovar"), 4: ("Aprovar", None)})

    r = andamento(ler_decisoes(tmp_path)).set_index("comprador")

    assert dict(r.loc["Ana"]) == {"itens": 2, "resp_comprador": 2, "resp_gerente": 1,
                                  "aprovados": 1, "rejeitados": 0, "pendentes": 1}
    assert r.loc["Bia", "pendentes"] == 1
