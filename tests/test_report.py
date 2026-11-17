from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from app.decisions import load_decisions
from app.import_decisions import import_decisions
from app.report import (
    _eh_mes,
    free_path,
    COL_CODIGO,
    pending_priorities,
    write_packages,
    write_workbook,
)


def _resultado():
    linhas = []
    casos = [
        ("Rede Top", "1", "principal", "Ana", "Bia"),
        ("Rede Top", "2", "principal", "Ana", "Carlos"),
        ("Preceiro", "1", "principal", "Dora", "Bia"), ("Preceiro", "3", "outros", "Dora", "Bia"),
    ]
    for bandeira, cod, forca, gerente, comprador in casos:
        linhas.append(
            {
                "gerente": gerente, "comprador": comprador, "quadrante": "d_list",
                "venda": 1200.0, "margem": 60.0, "motivo": "motivo da classificacao",
                "bandeira": bandeira, "cod_produto": cod, "cod_barras": "789" + cod,
                "produto": f"Produto {cod}", "departamento": "Bebidas", "grupo": "g",
                "subgrupo": "s", "sugerido_dlist": True, "lista": forca,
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


def test_so_a_lista_principal_sem_decisao_ou_adiadas_entram_na_lista():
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


def _cabecalho(ws):
    return [c.value for c in ws[1]]


def test_pacotes_por_papel_diretor_gerente_e_comprador(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    dossies = {("Rede Top", "1"): tmp_path / "d1.xlsx", ("Rede Top", "2"): tmp_path / "d2.xlsx"}

    pacotes = write_packages(listadas, _serie(), tmp_path / "saida", dossies=dossies)

    por_nome = {(p["papel"], p["nome"]): p for p in pacotes}
    assert set(por_nome) == {
        ("diretor", "Visão geral"), ("gerente", "Ana"), ("gerente", "Dora"),
        ("comprador", "Bia"), ("comprador", "Carlos"),
    }
    assert por_nome[("gerente", "Ana")]["itens"] == 2
    assert por_nome[("comprador", "Bia")]["itens"] == 2  # um da Rede Top e um do Preceiro
    assert por_nome[("comprador", "Carlos")]["dossies"] == [str(tmp_path / "d2.xlsx")]
    assert por_nome[("diretor", "Visão geral")]["dossies"] == []
    assert all(Path(p["arquivo"]).exists() for p in pacotes)
    assert Path(por_nome[("gerente", "Ana")]["arquivo"]).parent.name == "Gerentes"


def test_gerente_decide_comprador_da_parecer_e_o_responsavel_vem_preenchido(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = {(p["papel"], p["nome"]): p for p in write_packages(listadas, _serie(), tmp_path)}

    gerente = load_workbook(pacotes[("gerente", "Ana")]["arquivo"])["Rede Top"]
    comprador = load_workbook(pacotes[("comprador", "Bia")]["arquivo"])["Rede Top"]

    assert "Decisão" in _cabecalho(gerente)
    assert gerente.cell(2, _cabecalho(gerente).index("Responsável") + 1).value == "Ana"
    assert "Decisão" not in _cabecalho(comprador)
    assert _cabecalho(comprador)[-2:] == ["Parecer do comprador", "Motivo do parecer"]
    assert "De acordo" in comprador.data_validations.dataValidation[0].formula1


def test_resumo_do_diretor_tem_tabelas_por_gerente_e_comprador(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = {(p["papel"], p["nome"]): p for p in write_packages(listadas, _serie(), tmp_path)}

    resumo = load_workbook(pacotes[("diretor", "Visão geral")]["arquivo"])["Resumo"]

    texto = [c.value for linha in resumo.iter_rows() for c in linha]
    assert "Gerente" in texto and "Comprador" in texto and "Ana" in texto and "Carlos" in texto


def test_item_sem_gerente_gera_pacote_marcado_sem_responsavel(tmp_path):
    resultado = _resultado()
    resultado.loc[resultado["cod_produto"] == "2", ["gerente", "comprador"]] = "Sem informação"
    listadas = pending_priorities(resultado, _sem_decisoes())

    pacotes = write_packages(listadas, _serie(), tmp_path)

    sem = [p for p in pacotes if p["sem_responsavel"]]
    assert {p["papel"] for p in sem} == {"gerente", "comprador"}


def test_importa_o_arquivo_do_gerente_com_o_responsavel_prefilled(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = {(p["papel"], p["nome"]): p for p in write_packages(listadas, _serie(), tmp_path)}
    arquivo = Path(pacotes[("gerente", "Ana")]["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    ws.cell(2, _cabecalho(ws).index("Decisão") + 1, "Aprovado")  # sem preencher o Responsável
    livro.save(arquivo)
    db = tmp_path / "d.db"

    assert import_decisions(arquivo, db_path=db) == 1

    assert load_decisions(db).iloc[0]["decidido_por"] == "Ana"


def _decisoes(status, quando):
    return pd.DataFrame(
        {"bandeira": ["Rede Top"], "cod_produto": ["1"], "status": [status],
         "decidido_em": [quando]}
    )


def test_recusado_fica_6_meses_de_fora_e_depois_volta():
    hoje = pd.Timestamp("2026-11-16")
    recente = pending_priorities(_resultado(), _decisoes("recusado", "2026-06-01T10:00:00"), hoje)
    vencida = pending_priorities(_resultado(), _decisoes("recusado", "2026-05-15T10:00:00"), hoje)

    assert ("Rede Top", "1") not in set(zip(recente["bandeira"], recente["cod_produto"]))
    assert ("Rede Top", "1") in set(zip(vencida["bandeira"], vencida["cod_produto"]))


def test_aprovado_nunca_volta_e_adiado_sempre_volta():
    hoje = pd.Timestamp("2026-11-16")
    antigo = "2020-01-01T10:00:00"
    aprovado = pending_priorities(_resultado(), _decisoes("aprovado", antigo), hoje)
    adiado = pending_priorities(_resultado(), _decisoes("adiado", "2026-11-15T10:00:00"), hoje)

    assert ("Rede Top", "1") not in set(zip(aprovado["bandeira"], aprovado["cod_produto"]))
    assert ("Rede Top", "1") in set(zip(adiado["bandeira"], adiado["cod_produto"]))


def _pareceres():
    return pd.DataFrame(
        {
            "bandeira": ["Rede Top", "Rede Top"], "cod_produto": ["1", "2"],
            "comprador": ["Bia", "Carlos"], "parecer": ["de acordo", "discordo"],
            "motivo": ["", "item sazonal"],
        }
    )


def _gerente_com_pareceres(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = write_packages(
        listadas, _serie(), tmp_path, universo=_resultado(), pareceres=_pareceres(),
        papeis=("gerente",),
    )
    return load_workbook(next(p["arquivo"] for p in pacotes if p["nome"] == "Ana"))


def test_gerente_recebe_os_pareceres_compilados_e_os_que_discordam_vem_primeiro(tmp_path):
    ws = _gerente_com_pareceres(tmp_path)["Rede Top"]
    cab = _cabecalho(ws)

    assert cab.index("Parecer do comprador") < cab.index("Perfil")  # ao lado do comprador
    assert cab[-3:] == ["Decisão", "Motivo da decisão", "Responsável"]
    pareceres = [ws.cell(r, cab.index("Parecer do comprador") + 1).value for r in (2, 3)]
    assert pareceres == ["Discordo", "De acordo"]
    assert ws.cell(2, cab.index("Motivo do parecer") + 1).value == "item sazonal"
    assert ws.cell(2, cab.index(COL_CODIGO) + 1).value == "2"


def test_item_sem_parecer_aparece_como_sem_parecer_para_o_gerente(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())

    pacotes = write_packages(
        listadas, _serie(), tmp_path, pareceres=_pareceres().iloc[:1], papeis=("gerente",)
    )

    ws = load_workbook(next(p["arquivo"] for p in pacotes if p["nome"] == "Ana"))["Rede Top"]
    cab = _cabecalho(ws)
    valores = {ws.cell(r, cab.index("Parecer do comprador") + 1).value for r in (2, 3)}
    assert valores == {"De acordo", "Sem parecer"}


def _textos_da_aba(ws):
    return [c.value for linha in ws.iter_rows() for c in linha if c.value is not None]


def test_primeira_aba_traz_o_compilado_de_indicadores(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = write_packages(listadas, _serie(), tmp_path, universo=_resultado())
    diretor = next(p["arquivo"] for p in pacotes if p["papel"] == "diretor")

    resumo = load_workbook(diretor)["Resumo"]
    textos = _textos_da_aba(resumo)

    for rotulo in ("SKUs avaliados", "SKUs no quadrante D-List", "SKUs prioritários para decidir",
                   "Venda impactada (12 meses)", "Estoque parado (a custo)",
                   "Margem impactada (12 meses)", "% da venda do portfólio"):
        assert rotulo in textos
    assert resumo["A6"].value == 4  # 4 SKUs avaliados (3 da lista principal + 1 de outros)
    assert resumo["C6"].value == 3  # prioridades para decidir


def test_indicadores_do_gerente_usam_so_a_carteira_dele(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    pacotes = write_packages(listadas, _serie(), tmp_path, universo=_resultado())
    ana = next(p["arquivo"] for p in pacotes if p["nome"] == "Ana")

    resumo = load_workbook(ana)["Resumo"]

    assert resumo["A6"].value == 2 and resumo["C6"].value == 2  # só os 2 SKUs da Ana


def test_painel_do_gerente_mostra_os_pareceres_no_lugar_do_perfil(tmp_path):
    textos = _textos_da_aba(_gerente_com_pareceres(tmp_path)["Resumo"])

    assert "Pareceres: discordo" in textos and "Itens novos no sortimento" not in textos


def test_grafico_do_resumo_aponta_para_a_aba_resumo(tmp_path):
    listadas = pending_priorities(_resultado(), _sem_decisoes())
    caminho = write_packages(listadas, _serie(), tmp_path, universo=_resultado())[0]["arquivo"]

    graficos = load_workbook(caminho)["Resumo"]._charts  # pylint: disable=protected-access

    assert graficos, "o gráfico por departamento não foi criado"
    referencias = [serie.val.numRef.f for serie in graficos[0].series]
    assert all(r.startswith("'Resumo'!") or r.startswith("Resumo!") for r in referencias)
