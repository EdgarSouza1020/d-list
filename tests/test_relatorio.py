import pandas as pd
import pytest
from openpyxl import load_workbook

from app import config
from app.relatorio import (
    corpo_email, dados_comprador, gerar_todos, gravar_comprador, ler_contatos, tabela_itens,
)

GERACAO = pd.Timestamp("2026-12-10 08:00")


def _item(cod, comprador, sugerido=True, quadrante="d_list", estoque=100.0, venda=1000.0,
          bandeira="Rede Top", departamento="Bebidas", alerta=False, produto=None):
    return {
        "chave_sku": f"{bandeira}|{cod}", "bandeira": bandeira, "cod_produto": cod,
        "cod_barras": f"789{cod}", "produto": produto or f"Produto {cod}",
        "departamento": departamento, "grupo": "g", "subgrupo": "Sub", "comprador": comprador,
        "gerente": "Gerente", "sugerido_dlist": sugerido, "quadrante": quadrante,
        "prioridade": "alta" if sugerido else "", "protegido_curva_a": False,
        "alerta_maturacao": alerta,
        "alerta_motivo": "Vende pouco desde que entrou" if alerta else "",
        "primeira_venda": pd.Timestamp("2026-09-01"), "valor_estoque": estoque, "venda": venda,
        "estoque_total": 10.0, "lojas_ativas": 5.0, "skus_no_subgrupo": 20.0,
        "posicao_venda_subgrupo": 18.0, "decil_venda_subgrupo": 9.0, "curva": "C",
        "venda_mediana_mes": 100.0, "subgrupo_venda_mediana_mes": 400.0,
        "qtde_mediana_mes": 2.0, "subgrupo_qtde_mediana_mes": 8.0, "margem_pct": 0.10,
        "subgrupo_margem_pct": 0.20,
        "pmv": 12.5, "mercado_preco_medio": 10.0, "price_index": 125.0, "pct_venda_oferta": 0.3,
        "performance_mercado": "Boa performance no mercado",
        "mercado_curva": "A", "mercado_valor": 5000.0,
        "mercado_periodo": "ult 52 sem - até s45 08/11/26",
        "mes_referencia": pd.Timestamp("2026-11-01"),
    }


def _resultado():
    return pd.DataFrame([
        _item("1", "Ana Souza", estoque=300.0, venda=3000.0),
        _item("2", "Ana Souza", estoque=100.0, venda=1000.0, departamento="Limpeza"),
        _item("3", "Ana Souza", sugerido=False, quadrante="estrela", estoque=999.0),
        _item("4", "Ana Souza", sugerido=False, quadrante="em_maturacao", alerta=True),
        _item("5", "Bia Lima", estoque=50.0, venda=500.0, bandeira="Preceiro"),
        _item("6", "Caio Dias", sugerido=False, quadrante="nicho"),
        _item("7", "Sem informação", estoque=70.0, venda=700.0),
    ])


def test_gera_um_arquivo_por_comprador_mais_o_da_diretoria_e_o_manifest(tmp_path):
    pasta = gerar_todos(_resultado(), tmp_path, GERACAO, contatos=tmp_path / "nao_existe.csv")

    assert pasta == tmp_path / "2026-12"
    arquivos = sorted(p.name for p in pasta.glob("*.xlsx"))
    assert arquivos == [
        "D-LIST 2026-12 - Comprador - Ana Souza.xlsx",
        "D-LIST 2026-12 - Comprador - Bia Lima.xlsx",
        "D-LIST 2026-12 - Diretoria.xlsx",
    ]  # Caio Dias (sem item sugerido) e "Sem informação" não recebem
    assert not list(pasta.glob("*.html")) and not (pasta / "manifest.csv").exists()
    # o material do n8n fica à parte, longe da pasta do time comercial
    assert len(list((config.ENVIO_DIR / "2026-12").glob("*.html"))) == 3


def test_manifest_traz_numeros_assunto_e_o_email_quando_ha_contatos(tmp_path):
    contatos = tmp_path / "contatos.csv"
    contatos.write_text("nome;email\nAna Souza;ana@empresa.com\nDiretoria;diretor@empresa.com\n",
                        encoding="utf-8")

    gerar_todos(_resultado(), tmp_path, GERACAO, contatos=contatos)
    manifest = pd.read_csv(config.ENVIO_DIR / "2026-12" / "manifest.csv", sep=";",
                           encoding="utf-8-sig", keep_default_na=False).set_index("destinatario")

    assert manifest.loc["Ana Souza", "email"] == "ana@empresa.com"
    assert manifest.loc["Bia Lima", "email"] == ""
    assert manifest.loc["Ana Souza", "itens_sugeridos"] == 2
    assert manifest.loc["Ana Souza", "estoque_parado"] == 400.0
    assunto = "D-LIST 12/2026: {} na sua carteira"
    assert manifest.loc["Ana Souza", "assunto"] == assunto.format("2 itens sugeridos")
    assert manifest.loc["Bia Lima", "assunto"] == assunto.format("1 item sugerido")
    assert "Caio Dias" not in manifest.index  # sem item sugerido: sem e-mail
    assert manifest.loc["Diretoria", "email"] == "diretor@empresa.com"
    assert manifest.loc["Diretoria", "itens_sugeridos"] == 4  # inclui quem está sem comprador


def test_excel_do_comprador_tem_resumo_itens_alertas_e_como_ler(tmp_path):
    pasta = gerar_todos(_resultado(), tmp_path, GERACAO, contatos=tmp_path / "x.csv")

    livro = load_workbook(pasta / "D-LIST 2026-12 - Comprador - Ana Souza.xlsx")

    assert livro.sheetnames == ["Resumo", "Visão geral", "Itens D-LIST", "Alertas de itens novos",
                                "Como ler"]
    visao = livro["Visão geral"]
    # Ana tem 3 itens analisados (2 D-List na lista, 1 estrela) e 1 em maturação
    assert visao["A4"].value == ("Foram analisados 3 itens: 1 estrela, 0 nicho, 0 atenção e 2 "
                                 "D-List. Destes, 2 seguem para a lista de D-LIST.")
    resumo = livro["Resumo"]
    assert resumo["A4"].value == "2"  # itens sugeridos
    assert resumo["C4"].value == "R$ 400"  # estoque parado
    itens = livro["Itens D-LIST"]
    cabecalho = [c.value for c in itens[2]]
    assert "Produto" in cabecalho and "Estoque (R$ a custo)" in cabecalho
    produtos = [itens.cell(r, cabecalho.index("Produto") + 1).value for r in (3, 4, 5)]
    assert produtos == ["Produto 1", "Produto 2", None]  # do maior para o menor estoque
    assert livro["Alertas de itens novos"]["C3"].value == "Produto 4"


def test_excel_de_comprador_sem_sugestao_traz_o_aviso(tmp_path):
    resultado = _resultado()
    dados = gravar_comprador("Caio Dias", resultado[resultado["comprador"] == "Caio Dias"],
                             tmp_path, GERACAO, tmp_path)

    livro = load_workbook(dados["arquivo"])

    assert livro["Resumo"]["A4"].value == "0"
    assert "Nenhum item" in livro["Resumo"]["A9"].value
    assert livro["Itens D-LIST"]["A3"].value == "Nenhum item sugerido neste mês."


def test_excel_da_diretoria_traz_todos_os_compradores_inclusive_sem_sugestao(tmp_path):
    pasta = gerar_todos(_resultado(), tmp_path, GERACAO, contatos=tmp_path / "x.csv")

    livro = load_workbook(pasta / "D-LIST 2026-12 - Diretoria.xlsx")

    assert livro.sheetnames == ["Resumo", "Visão geral", "Por comprador", "Por departamento",
                                "Todos os itens", "Alertas de itens novos", "Como ler"]
    por_bandeira = {linha[0].value: linha[2].value for linha in livro["Visão geral"].iter_rows(
        min_row=1, max_col=3) if linha[0].value in ("Rede Top", "Preceiro")}
    assert por_bandeira == {"Rede Top": 5, "Preceiro": 1}  # itens analisados por bandeira
    assert livro["Resumo"]["A4"].value == "4"
    por_comprador = {linha[0].value: linha[1].value for linha in livro["Por comprador"].iter_rows(
        min_row=2, max_col=2)}
    assert por_comprador == {"Ana Souza": 2, "Bia Lima": 1, "Sem informação": 1, "Caio Dias": 0}
    todos = livro["Todos os itens"]
    assert [c.value for c in todos[2]][:3] == ["Bandeira", "Comprador", "Gerente"]


def test_tabela_de_itens_vem_do_maior_para_o_menor_estoque_e_formata_a_posicao():
    lista = _resultado().query("sugerido_dlist and comprador == 'Ana Souza'")

    t = tabela_itens(lista)

    assert list(t["Produto"]) == ["Produto 1", "Produto 2"]
    assert list(t["Posição no subgrupo"]) == ["18 de 20", "18 de 20"]
    assert list(t["Mercado"]) == ["Boa performance no mercado | Curva A"] * 2


def test_corpo_do_email_tem_nome_numeros_e_o_anexo():
    dados = dados_comprador(_resultado().query("comprador == 'Ana Souza'"))
    contexto = {"escopo": "Comprador: Ana Souza", "periodo": {"ano_movel": "dez/2025 a nov/2026"},
                "geracao": GERACAO}

    html = corpo_email(dados, contexto, "Olá, Ana!", "relatorio.xlsx")

    for trecho in ("Olá, Ana!", "R$ 400", "relatorio.xlsx", "Produto 1",
                   "1 item(ns) novo(s) em alerta", "dez/2025 a nov/2026"):
        assert trecho in html


def test_nome_de_arquivo_nao_leva_acento_nem_ponto_no_fim(tmp_path):
    resultado = pd.DataFrame([_item("1", "Gabriel Arthur - Pad. Ind.."),
                              _item("2", "Sérgio Carlini")])

    pasta = gerar_todos(resultado, tmp_path, GERACAO, contatos=tmp_path / "x.csv")

    nomes = {p.name for p in pasta.glob("*.xlsx")}
    assert "D-LIST 2026-12 - Comprador - Gabriel Arthur - Pad. Ind.xlsx" in nomes
    assert "D-LIST 2026-12 - Comprador - Sergio Carlini.xlsx" in nomes


def test_contatos_aceita_ponto_e_virgula_ou_virgula_e_ignora_maiusculas(tmp_path):
    arquivo = tmp_path / "contatos.csv"
    arquivo.write_text("Nome,Email\nAna Souza,ana@x.com\n", encoding="utf-8")

    assert ler_contatos(arquivo) == {"ana souza": "ana@x.com"}
    assert ler_contatos(tmp_path / "nao_existe.csv") == {}


@pytest.mark.parametrize("coluna", ["sugerido_dlist", "quadrante", "alerta_maturacao"])
def test_dados_do_comprador_nao_alteram_o_resultado_original(coluna):
    resultado = _resultado()
    antes = resultado[coluna].tolist()

    dados_comprador(resultado[resultado["comprador"] == "Ana Souza"])

    assert resultado[coluna].tolist() == antes


def _com_um_item_em_bloqueio():
    r = _resultado()
    r["em_bloqueio"], r["aprovado_em"] = False, ""
    r["lojas_ativas_sem_estoque"] = 0
    alvo = r["cod_produto"] == "3"  # item da Ana que já estava aprovado
    r.loc[alvo, ["em_bloqueio", "aprovado_em", "lojas_ativas_sem_estoque"]] = [True, "2026-11", 2]
    r.loc[alvo, "sugerido_dlist"] = False
    return r


def test_item_aprovado_aparece_na_aba_em_bloqueio_e_nao_conta_como_sugestao_nova(tmp_path):
    resultado = _com_um_item_em_bloqueio()
    carteira = resultado[resultado["comprador"] == "Ana Souza"]

    dados = dados_comprador(carteira)

    assert dados["itens"] == 2 and dados["n_bloqueio"] == 1  # os dois números separados
    assert dados["lojas_bloquear_agora"] == 2
    linha = dados["tabela_bloqueio"].iloc[0]
    assert linha["Aprovado em"] == "11/2026" and linha["Código"] == "3"
    pasta = gerar_todos(resultado, tmp_path, GERACAO, contatos=tmp_path / "x.csv")
    livro = load_workbook(pasta / "D-LIST 2026-12 - Comprador - Ana Souza.xlsx")
    assert "Em bloqueio" in livro.sheetnames
    assert "Em bloqueio" not in load_workbook(
        pasta / "D-LIST 2026-12 - Comprador - Bia Lima.xlsx").sheetnames


def test_email_cobra_o_bloqueio_dos_itens_ja_aprovados():
    resultado = _com_um_item_em_bloqueio()
    dados = dados_comprador(resultado[resultado["comprador"] == "Ana Souza"])
    contexto = {"escopo": "Comprador: Ana Souza", "periodo": {"ano_movel": "dez/2025 a nov/2026"},
                "geracao": GERACAO}

    html = corpo_email(dados, contexto, "Olá, Ana!", "relatorio.xlsx")

    assert "1 item(ns) já aprovados" in html and "2 loja(s)" in html and "Em bloqueio" in html
