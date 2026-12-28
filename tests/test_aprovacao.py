import pandas as pd
from openpyxl import load_workbook

from app.aprovacao import (
    APROVADO, PENDENTE, REJEITADO, andamento, aplicar_historico, aprovados, gravar_planilhas,
    ler_decisoes, pendencias, situacao, vigentes,
)

MES = pd.Timestamp("2026-12-10")


def _classificacao():
    itens = [("Rede Top", "1", "Ana", 300.0), ("Rede Top", "2", "Ana", 200.0),
             ("Preceiro", "3", "Bia", 100.0), ("Rede Top", "4", "Ana", 999.0),
             ("Rede Top", "5", "Sem informação", 50.0)]
    return pd.DataFrame({
        "bandeira": [i[0] for i in itens], "cod_produto": [i[1] for i in itens],
        "comprador": [i[2] for i in itens], "valor_estoque": [i[3] for i in itens],
        "produto": [f"Produto {i[1]}" for i in itens], "subgrupo": "Sub", "gerente": "Gui",
        "performance_mercado": "Boa performance no mercado", "mercado_curva": "A",
        "sugerido_dlist": [True, True, True, False, True],
    })


def _planilha(pasta, comprador):
    return pasta / "2026-12" / f"D-LIST 2026-12 - Aprovação - {comprador}.xlsx"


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


def test_uma_planilha_por_comprador_com_so_os_itens_dele_do_maior_para_o_menor_estoque(tmp_path):
    feito = gravar_planilhas(_classificacao(), MES, tmp_path)

    assert sorted(p.name for p in feito["criadas"]) == [
        "D-LIST 2026-12 - Aprovação - Ana.xlsx", "D-LIST 2026-12 - Aprovação - Bia.xlsx"]
    assert feito["sem_comprador"] == 1  # o item 5 não tem a quem aprovar
    ws = load_workbook(_planilha(tmp_path, "Ana"))["Itens"]
    assert [ws.cell(r, 2).value for r in (3, 4, 5)] == ["1", "2", None]
    assert ws.cell(2, 9).value == "Decisão do comprador"


def test_planilha_do_mes_nunca_e_sobrescrita(tmp_path):
    gravar_planilhas(_classificacao(), MES, tmp_path)
    _responder(_planilha(tmp_path, "Ana"), {3: ("Aprovar", "Aprovar")})

    de_novo = gravar_planilhas(_classificacao(), MES, tmp_path)

    assert not de_novo["criadas"] and len(de_novo["mantidas"]) == 2
    decisoes = ler_decisoes(tmp_path)
    assert decisoes[decisoes["comprador"] == "Ana"]["situacao"].tolist()[0] == APROVADO


def test_so_e_aprovado_quem_os_dois_aprovaram(tmp_path):
    gravar_planilhas(_classificacao(), MES, tmp_path)
    _responder(_planilha(tmp_path, "Ana"), {3: ("Aprovar", "Aprovar"), 4: ("Aprovar", "Rejeitar")})
    _responder(_planilha(tmp_path, "Bia"), {3: ("Aprovar", None)})

    decisoes = ler_decisoes(tmp_path).set_index("cod_produto")

    assert decisoes.loc[["1", "2", "3"], "situacao"].tolist() == [APROVADO, REJEITADO, PENDENTE]
    assert list(aprovados(decisoes.reset_index())["cod_produto"]) == ["1"]


def test_planilha_antiga_de_comprador_fora_do_escopo_nao_conta_nem_cobra(tmp_path):
    nomes = ["Sonemar Lotti", "Sonemar Lotti", "Bia", "Ana", "Bia"]
    itens = _classificacao().assign(comprador=nomes)
    gravar_planilhas(itens, MES, tmp_path)

    decisoes = ler_decisoes(tmp_path)

    assert "Sonemar Lotti" not in set(decisoes["comprador"])
    assert "Sonemar Lotti" not in set(pendencias(decisoes, {})["destinatario"])


def test_pasta_vazia_nao_tem_decisoes(tmp_path):
    assert ler_decisoes(tmp_path).empty


def test_andamento_conta_respostas_por_comprador(tmp_path):
    gravar_planilhas(_classificacao(), MES, tmp_path)
    _responder(_planilha(tmp_path, "Ana"), {3: ("Aprovar", "Aprovar"), 4: ("Aprovar", None)})

    r = andamento(ler_decisoes(tmp_path)).set_index("comprador")

    assert dict(r.loc["Ana"]) == {"itens": 2, "resp_comprador": 2, "resp_gerente": 1,
                                  "aprovados": 1, "rejeitados": 0, "pendentes": 1}
    assert r.loc["Bia", "pendentes"] == 1


def test_pendencias_listam_quem_ainda_nao_respondeu_com_o_email(tmp_path):
    gravar_planilhas(_classificacao(), MES, tmp_path)
    # Ana respondeu os dois itens; o gerente só o primeiro. Bia não respondeu nada.
    _responder(_planilha(tmp_path, "Ana"), {3: ("Aprovar", "Aprovar"), 4: ("Rejeitar", None)})

    r = pendencias(ler_decisoes(tmp_path), {"bia": "bia@x.com"}).set_index(
        ["tipo", "destinatario"])

    assert r.loc[("comprador", "Bia"), "itens_pendentes"] == 1
    assert r.loc[("comprador", "Bia"), "email"] == "bia@x.com"
    assert ("comprador", "Ana") not in r.index  # respondeu tudo
    assert ("gerente", "Gui") in r.index
    # o item rejeitado pelo comprador não espera mais o gerente: sobra só o da Bia
    assert r.loc[("gerente", "Gui"), "itens_pendentes"] == 1
    assert r.loc[("gerente", "Gui"), "aprovados"] == 1


def test_sem_pendencia_a_lista_vem_vazia(tmp_path):
    assert pendencias(ler_decisoes(tmp_path), {}).empty


def _decisoes_antigas(mes_lista="2026-11"):
    """Item 1 aprovado, item 2 rejeitado e item 3 pendente na lista de `mes_lista`."""
    return pd.DataFrame({
        "bandeira": "Rede Top", "cod_produto": ["1", "2", "3"], "produto": "P", "subgrupo": "S",
        "comprador": "Ana", "gerente": "Gui", "mes_lista": mes_lista,
        "decisao_comprador": ["Aprovar", "Rejeitar", ""], "decisao_gerente": ["Aprovar", "", ""],
        "situacao": [APROVADO, REJEITADO, PENDENTE],
    })


def _novo_mes():
    """A lista do mês seguinte: os itens 1, 2 e 3 de antes e um item novo (4)."""
    return pd.DataFrame({
        "bandeira": "Rede Top", "cod_produto": ["1", "2", "3", "4"], "produto": "P",
        "subgrupo": "S", "comprador": "Ana", "gerente": "Gui",
        "valor_estoque": [4.0, 3.0, 2.0, 1.0],
        "performance_mercado": "Boa performance no mercado", "mercado_curva": "A",
        "sugerido_dlist": True,
    })


def test_item_aprovado_vira_em_bloqueio_e_deixa_de_ser_sugestao_nova():
    r = aplicar_historico(_novo_mes(), _decisoes_antigas(), pd.Timestamp("2026-12-10"))

    item1 = r.set_index("cod_produto").loc["1"]
    assert item1["em_bloqueio"] and item1["aprovado_em"] == "2026-11"
    assert not item1["sugerido_dlist"]  # não conta como item novo
    assert r.set_index("cod_produto").loc["4", "sugerido_dlist"]  # item novo segue sugerido


def test_rejeitado_nao_volta_por_6_meses_e_depois_volta():
    decisoes = _decisoes_antigas("2026-11")

    cedo = aplicar_historico(_novo_mes(), decisoes, pd.Timestamp("2027-04-10")).set_index(
        "cod_produto")  # 5 meses depois
    tarde = aplicar_historico(_novo_mes(), decisoes, pd.Timestamp("2027-05-10")).set_index(
        "cod_produto")  # 6 meses depois

    assert cedo.loc["2", "rejeitado_recente"] and not cedo.loc["2", "sugerido_dlist"]
    assert not tarde.loc["2", "rejeitado_recente"] and tarde.loc["2", "sugerido_dlist"]


def test_planilha_do_mes_novo_nao_leva_aprovados_nem_rejeitados_recentes(tmp_path):
    r = aplicar_historico(_novo_mes(), _decisoes_antigas(), pd.Timestamp("2026-12-10"))

    gravar_planilhas(r, MES, tmp_path)

    ws = load_workbook(_planilha(tmp_path, "Ana"))["Itens"]
    assert [ws.cell(linha, 2).value for linha in (3, 4, 5)] == ["3", "4", None]  # só 3 e 4


def test_sem_historico_nada_muda():
    r = aplicar_historico(_novo_mes(), _decisoes_antigas().iloc[:0], pd.Timestamp("2026-12-10"))

    assert r["sugerido_dlist"].all() and not r["em_bloqueio"].any()


def test_item_pendente_em_dois_meses_so_e_cobrado_uma_vez():
    antigo = _decisoes_antigas("2026-11")
    novo = antigo[antigo["cod_produto"] == "3"].assign(mes_lista="2026-12")
    todas = pd.concat([antigo, novo], ignore_index=True)

    atuais = vigentes(todas).set_index("cod_produto")
    cobrados = pendencias(todas, {}).set_index(["tipo", "destinatario"])

    assert atuais.loc["3", "mes_lista"] == "2026-12"
    assert cobrados.loc[("comprador", "Ana"), "itens_pendentes"] == 1
