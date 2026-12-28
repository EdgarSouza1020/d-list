import pandas as pd
from openpyxl import load_workbook

from app import acompanhamento as acomp
from app.acompanhamento_excel import gerar_todos
from app.envio import avisos_de_estoque

DIA1, DIA2 = pd.Timestamp("2026-12-07"), pd.Timestamp("2026-12-08")


def _decisoes():
    return pd.DataFrame({
        "bandeira": ["Rede Top", "Rede Top", "Preceiro", "Rede Top"],
        "cod_produto": ["1", "2", "3", "4"],
        "produto": ["Produto 1", "Produto 2", "Produto 3", "Produto 4"],
        "subgrupo": "Sub", "comprador": ["Ana", "Ana", "Bia", "Ana"],
        "gerente": ["Gui", "Gui", "Gui", "Gui"],
        "decisao_comprador": ["Aprovar", "Aprovar", "Aprovar", "Aprovar"],
        "decisao_gerente": ["Aprovar", "Aprovar", "Aprovar", "Rejeitar"],
        "mes_lista": "2026-12",
        "situacao": ["Aprovado", "Aprovado", "Aprovado", "Rejeitado"],
    })


def _estoque(dia, qtde_item1_loja7=10.0):
    linhas = [
        ("1", "007", "Ativo", qtde_item1_loja7), ("1", "009", "Bloqueado", 5.0),
        ("1", "010", "Bloqueado", 0.0), ("2", "007", "Bloqueado", 0.0),
        ("3", "011", "Bloqueado", 4.0), ("4", "007", "Ativo", 99.0),
    ]
    return pd.DataFrame({
        "idproduto": [x[0] for x in linhas], "idunidade": [x[1] for x in linhas],
        "status": [x[2] for x in linhas], "estoque": [x[3] for x in linhas],
        "custo_estoque": 2.0, "data": dia,
    })


def _aprovados():
    return _decisoes().query("situacao == 'Aprovado'")


def test_situacao_de_cada_loja_e_valor_a_custo():
    lojas = acomp.por_loja(_aprovados(), _estoque(DIA1)).set_index(["cod_produto", "loja"])

    assert lojas.loc[("1", "007"), "situacao"] == acomp.FALTA_BLOQUEAR
    assert lojas.loc[("1", "009"), "situacao"] == acomp.BLOQUEADO_COM_ESTOQUE
    assert lojas.loc[("1", "010"), "situacao"] == acomp.ENCERRADO
    assert lojas.loc[("1", "009"), "valor"] == 10.0  # 5 un. x R$ 2
    assert "4" not in lojas.index.get_level_values(0)  # rejeitado não é acompanhado


def test_por_item_conta_lojas_e_soma_estoque(tmp_path):
    lojas = acomp.por_loja(_aprovados(), _estoque(DIA1))
    lojas = acomp.com_variacao(lojas, acomp.atualizar_historico(lojas, tmp_path / "h.parquet"))
    item1 = acomp.por_item(lojas).set_index("cod_produto").loc["1"]

    contagem = (item1["lojas"], item1["falta"], item1["com_estoque"], item1["encerradas"])
    assert contagem == (3, 1, 1, 1)
    assert item1["estoque"] == 15.0


def test_variacao_compara_com_a_primeira_foto(tmp_path):
    caminho = tmp_path / "historico.parquet"
    primeira = acomp.por_loja(_aprovados(), _estoque(DIA1))
    acomp.atualizar_historico(primeira, caminho)

    hoje = acomp.por_loja(_aprovados(), _estoque(DIA2, qtde_item1_loja7=4.0))
    historico = acomp.atualizar_historico(hoje, caminho)
    t = acomp.com_variacao(hoje, historico).set_index(["cod_produto", "loja"])

    assert t.loc[("1", "007"), "estoque_inicial"] == 10.0
    assert t.loc[("1", "007"), "variacao"] == -6.0
    assert historico["data"].nunique() == 2


def test_rodar_de_novo_no_mesmo_dia_substitui_a_foto(tmp_path):
    caminho = tmp_path / "historico.parquet"
    lojas = acomp.por_loja(_aprovados(), _estoque(DIA1))

    acomp.atualizar_historico(lojas, caminho)
    historico = acomp.atualizar_historico(lojas, caminho)

    assert len(historico) == len(lojas)


def test_gera_um_excel_por_comprador_gerente_e_o_da_diretoria(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.HISTORICO_ESTOQUE_PATH", tmp_path / "h.parquet")

    pasta = gerar_todos(_decisoes(), _estoque(DIA1), tmp_path / "saida")

    assert sorted(p.name for p in pasta.glob("*.xlsx")) == [
        "Acompanhamento - Comprador - Ana.xlsx", "Acompanhamento - Comprador - Bia.xlsx",
        "Acompanhamento - Diretoria.xlsx", "Acompanhamento - Gerente - Gui.xlsx",
    ]
    ana = load_workbook(pasta / "Acompanhamento - Comprador - Ana.xlsx")
    assert ana.sheetnames == ["Resumo", "Por item", "Por loja", "Concluídos", "Como ler"]
    assert ana["Resumo"]["A4"].value == "2"  # itens aprovados da Ana
    diretoria = load_workbook(pasta / "Acompanhamento - Diretoria.xlsx")
    assert "Aprovações" in diretoria.sheetnames
    assert "Posição de 07/12/2026" in diretoria["Resumo"]["A2"].value


def test_sem_item_aprovado_nao_gera_nada(tmp_path):
    sem_aprovados = _decisoes().assign(situacao="Pendente")

    assert gerar_todos(sem_aprovados, _estoque(DIA1), tmp_path) is None
    assert not list(tmp_path.glob("*.xlsx"))


def _lojas_do_dia(tmp_path, linhas, dia=DIA1, historico=None):
    """linhas = [(produto, loja, status, estoque)] do item aprovado "1" (a "Ana")."""
    estoque = pd.DataFrame({
        "idproduto": [x[0] for x in linhas], "idunidade": [x[1] for x in linhas],
        "status": [x[2] for x in linhas], "estoque": [x[3] for x in linhas],
        "custo_estoque": 2.0, "data": dia,
    })
    lojas = acomp.por_loja(_aprovados(), estoque)
    return acomp.com_variacao(lojas, acomp.atualizar_historico(lojas, historico or tmp_path / "h"))


def test_loja_ativa_sem_estoque_e_obrigatoria_e_a_com_estoque_so_falta_bloquear(tmp_path):
    lojas = _lojas_do_dia(tmp_path, [("1", "007", "Ativo", 0.0), ("1", "009", "Ativo", 8.0)])
    por_loja = lojas.set_index("loja")["situacao"]

    assert por_loja["007"] == acomp.BLOQUEAR_AGORA
    assert por_loja["009"] == acomp.FALTA_BLOQUEAR
    item = acomp.por_item(lojas).iloc[0]
    assert item["bloquear_agora"] == 1 and item["lojas_bloquear"] == "007"


def test_aviso_diario_so_sai_quando_ha_loja_ativa_sem_estoque(tmp_path):
    com_acao = _lojas_do_dia(tmp_path, [("1", "007", "Ativo", 0.0), ("1", "009", "Ativo", 8.0)])
    sem_acao = _lojas_do_dia(tmp_path, [("1", "007", "Ativo", 5.0), ("1", "009", "Bloqueado", 0.0)])

    avisos = avisos_de_estoque(com_acao, {"ana": "ana@x.com"})

    assert [a["destinatario"] for a in avisos] == ["Ana"] and avisos[0]["email"] == "ana@x.com"
    assert avisos[0]["lojas_bloquear"] == 1 and "1 loja para bloquear" in avisos[0]["assunto"]
    assert "007" in avisos[0]["corpo_html"] and "Produto 1" in avisos[0]["corpo_html"]
    assert not avisos_de_estoque(sem_acao, {})  # nada a bloquear: sem e-mail


def test_principais_pontos_falam_de_acao_andamento_e_estoque_parado(tmp_path):
    historico = tmp_path / "h"
    primeira = [("1", "007", "Ativo", 10.0), ("1", "009", "Bloqueado", 6.0),
                ("1", "010", "Bloqueado", 0.0)]
    _lojas_do_dia(tmp_path, primeira, DIA1, historico)
    # 9 dias depois: a loja 007 zerou e segue ativa; a 009 continua com o mesmo estoque
    dia9 = DIA1 + pd.Timedelta(days=9)
    lojas = _lojas_do_dia(tmp_path, [("1", "007", "Ativo", 0.0), ("1", "009", "Bloqueado", 6.0),
                                     ("1", "010", "Bloqueado", 0.0)], dia9, historico)

    texto = " ".join(acomp.principais_pontos(lojas))

    assert "Ação obrigatória: 1 loja(s)" in texto
    assert "Andamento: 1 de 3" in texto
    assert "Escoamento" in texto and "baixou" in texto
    assert "Dificuldade para baixar" in texto and "Produto 1" in texto  # a loja 009 não baixou


def test_excel_do_acompanhamento_traz_os_principais_pontos(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.HISTORICO_ESTOQUE_PATH", tmp_path / "h.parquet")
    estoque = _estoque(DIA1).assign(estoque=[0.0, 5.0, 0.0, 0.0, 4.0, 99.0])  # a 007 do item 1: 0

    pasta = gerar_todos(_decisoes(), estoque, tmp_path / "saida")

    resumo = load_workbook(pasta / "Acompanhamento - Comprador - Ana.xlsx")["Resumo"]
    textos = [c.value for linha in resumo.iter_rows() for c in linha if c.value]
    assert "Principais pontos de hoje" in textos
    assert any("Ação obrigatória" in str(t) for t in textos)


def test_item_concluido_so_quando_todas_as_lojas_estao_bloqueadas_sem_estoque():
    lojas = pd.DataFrame({
        "bandeira": ["Rede Top"] * 4, "cod_produto": ["1", "1", "2", "2"],
        "situacao": [acomp.ENCERRADO, acomp.ENCERRADO, acomp.ENCERRADO,
                     acomp.BLOQUEADO_COM_ESTOQUE],
    })

    assert list(acomp.item_concluido(lojas)) == [True, True, False, False]
