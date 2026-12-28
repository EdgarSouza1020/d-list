"""Desenho dos relatórios em Excel (xlsxwriter): cartões, tabelas, gráficos e a lista de itens.

Este módulo só desenha. Os números chegam prontos de `app/relatorio.py`.
"""

import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from app.classify import MIN_SKUS_SUBGRUPO
from app.formato import PALETA_DECIL
from app.funil import ROTULO_QUADRANTE, resumo_em_frase

AZUL, AZUL_ESCURO, DOURADO = "#0082C8", "#0B3C5D", "#F9B000"
VERMELHO, VERDE, CINZA = "#D5161D", "#1E7A4C", "#9AA5B1"
CARD, BORDA, TEXTO, SUAVE = "#F3F7FB", "#DCE6F0", "#202A36", "#627284"
COR_MERCADO = [VERDE, DOURADO, VERMELHO, CINZA]
ULTIMA_COLUNA = 8  # o resumo ocupa as colunas A a I
ALTURA_LINHA = 20  # px de uma linha do Excel

# título -> (formato, largura) das colunas da lista de itens
COLUNAS_ITENS = {
    "Bandeira": ("txt", 11), "Comprador": ("txt", 22), "Gerente": ("txt", 16),
    "Departamento": ("txt", 18), "Subgrupo": ("txt", 24), "Código": ("txt", 10),
    "Produto": ("txt", 44), "Posição no subgrupo": ("centro", 12), "Decil": ("centro", 7),
    "Curva ABC": ("centro", 8), "Venda mediana/mês (R$)": ("brl", 14),
    "Venda mediana/mês do subgrupo (R$)": ("brl", 16), "Unid. mediana/mês": ("dec1", 11),
    "Unid. mediana/mês do subgrupo": ("dec1", 13), "Margem % (ano móvel)": ("pct", 12),
    "Margem % do subgrupo": ("pct", 12), "PMV nosso (R$)": ("brl2", 11),
    "PMV mercado (R$)": ("brl2", 11), "Índice de preço": ("dec1", 10),
    "% Venda em oferta (nosso)": ("pct", 11), "% Venda em oferta (mercado)": ("pct", 11),
    "Mercado": ("txt", 40),
    "Faturamento do item no mercado – 52 semanas (R$)": ("brl", 18), "Lojas ativas": ("int", 8),
    "Estoque (un.)": ("int", 10), "Estoque (R$ a custo)": ("brl", 14),
}

COMO_LER = [
    ("Aba Em bloqueio", "Itens que o comprador e o gerente já aprovaram e que ainda estão ativos "
     "em alguma loja. Não são sugestões novas e não entram nos números do topo. Aprovado precisa "
     "ser bloqueado em todas as lojas: as ativas SEM estoque devem ser bloqueadas agora."),
    ("Para que serve", "Lista os itens que o sistema sugere tirar do sortimento (D-LIST). O "
     "sistema SUGERE; a decisão é sempre de uma pessoa."),
    ("Quem é comparado com quem", "Cada item só é comparado com os outros do mesmo subgrupo e da "
     "mesma bandeira, no ano móvel (últimos 12 meses fechados). Açougue, FLV e Almoxarifado "
     f"ficam de fora. Subgrupo com menos de {MIN_SKUS_SUBGRUPO} itens comparáveis não é "
     "analisado, e item com menos de 90 dias de venda está em maturação."),
    ("Etapa 1: quadrante", "Venda em R$ (contra o item do meio do subgrupo) e margem % (contra a "
     "margem do subgrupo). Estrela, Nicho e Atenção ficam. Só o D-List segue."),
    ("Etapa 2: quartil", "Entre os D-List, avança quem está no pior quartil (os 25% mais fracos) "
     "em unidades vendidas E em margem % ao mesmo tempo. Item de curva A do subgrupo nunca é "
     "sugerido, e no máximo 25% dos itens de cada subgrupo saem por rodada."),
    ("Etapa 3: mercado (Nielsen)", "Não decide nada: complementa. Curva A = boa performance no "
     "mercado (o problema pode ser nosso: preço, exposição, ruptura); B = razoável; C = baixa."),
    ("Posição e decil", "Posição pela venda média mensal no subgrupo (1 = o que mais vende). "
     "Decil: 1 = os 10% melhores, 10 = os 10% piores."),
    ("Em vermelho", "Valor do item abaixo do valor do subgrupo (venda mediana, unidades ou "
     "margem)."),
    ("PMV e índice de preço", "PMV = preço médio de venda (venda ÷ unidades). Nosso: no ano móvel. "
     "Mercado: Nielsen, últimas 52 semanas. Índice de preço = PMV nosso ÷ PMV do mercado × 100 "
     "(100 = igual; acima de 100, mais caro que o mercado)."),
    ("% Venda em oferta", "Nosso: quanto da venda do item no ano móvel foi em oferta (venda em "
     "oferta ÷ venda total, somando os meses). Mercado: o mesmo no Nielsen (venda em valor com "
     "qualquer promoção, últimas 52 semanas). Muito acima ou abaixo do mercado indica que o item "
     "depende de oferta mais (ou menos) que o mercado."),
    ("Estoque", "Estoque de hoje, somando as lojas da bandeira, a custo."),
]


# ------------------------------------------------------------------ peças

def pagina(ws, repetir_linha: int | None = None, uma_pagina: bool = False) -> None:
    """Impressão: A4 em paisagem, uma página de largura (ou uma página só, no resumo)."""
    ws.set_landscape()
    ws.set_paper(9)
    ws.fit_to_pages(1, 1 if uma_pagina else 0)
    ws.set_margins(left=0.4, right=0.4, top=0.5, bottom=0.5)
    if repetir_linha is not None:
        ws.repeat_rows(repetir_linha)


def formatos(livro: xlsxwriter.Workbook) -> dict:
    base = {"font_name": "Calibri", "font_color": TEXTO, "valign": "vcenter"}
    borda = {"border": 1, "border_color": BORDA}

    def novo(**extra):
        return livro.add_format({**base, **extra})

    return {
        "titulo": novo(bold=True, font_size=20, font_color="#FFFFFF", bg_color=AZUL_ESCURO,
                       indent=1),
        "subtitulo": novo(font_size=11, font_color="#FFFFFF", bg_color=AZUL, indent=1),
        "secao": novo(bold=True, font_size=13, font_color=AZUL_ESCURO, bottom=2,
                      bottom_color=AZUL),
        "cab": novo(bold=True, font_color="#FFFFFF", bg_color=AZUL, align="center",
                    text_wrap=True, **borda),
        "txt": novo(**borda),
        "centro": novo(align="center", **borda),
        "int": novo(num_format="#,##0", **borda),
        "dec1": novo(num_format="#,##0.0", **borda),
        "brl": novo(num_format='"R$" #,##0', **borda),
        "brl2": novo(num_format='"R$" #,##0.00', **borda),
        "pct": novo(num_format="0.0%", **borda),
        "data": novo(num_format="mm/yyyy", align="center", **borda),
        "texto": novo(text_wrap=True, valign="top"),
        "negrito": novo(bold=True, text_wrap=True, valign="top"),
        "vermelho": livro.add_format({"font_color": VERMELHO, "bold": True}),
        "aviso": novo(italic=True, font_color=SUAVE),
    }


def valor(ws, linha: int, col: int, dado, formato) -> None:
    """Escreve uma célula; vazio (NaN) vira célula em branco."""
    if dado is None or (not isinstance(dado, str) and pd.isna(dado)):
        ws.write_blank(linha, col, None, formato)
    elif isinstance(dado, pd.Timestamp):
        ws.write_datetime(linha, col, dado.to_pydatetime(), formato)
    else:
        ws.write(linha, col, dado.item() if hasattr(dado, "item") else dado, formato)


def mesclar(ws, linha: int, primeira: int, ultima: int, dado, formato) -> None:
    if primeira == ultima:
        valor(ws, linha, primeira, dado, formato)
    else:
        ws.merge_range(linha, primeira, linha, ultima, "" if pd.isna(dado) else dado, formato)


def cartao(livro, ws, posicao: tuple, texto: str, rotulo: str, cor: str) -> None:
    """Cartão de indicador: valor grande em cima, rótulo embaixo, barra de cor à esquerda."""
    linha, col = posicao
    estilo = {"bg_color": CARD, "border": 1, "border_color": BORDA, "align": "center",
              "valign": "vcenter", "font_name": "Calibri", "left": 5, "left_color": cor}
    ws.merge_range(linha, col, linha + 1, col + 1, texto, livro.add_format(
        {**estilo, "bold": True, "font_size": 22, "font_color": cor}))
    ws.merge_range(linha + 2, col, linha + 2, col + 1, rotulo, livro.add_format(
        {**estilo, "font_size": 10, "font_color": SUAVE, "text_wrap": True}))


def cabecalho(ws, f: dict, titulo: str, subtitulo: str) -> None:
    pagina(ws, uma_pagina=True)
    ws.hide_gridlines(2)
    ws.set_row(0, 38)
    ws.set_row(1, 22)
    ws.merge_range(0, 0, 0, ULTIMA_COLUNA, titulo, f["titulo"])
    ws.merge_range(1, 0, 1, ULTIMA_COLUNA, subtitulo, f["subtitulo"])
    for linha in (3, 4):
        ws.set_row(linha, 26)
    for col, largura in enumerate([26, 11, 16, 16, 3, 36, 14, 14, 14]):
        ws.set_column(col, col, largura)


def tabela_pequena(ws, f: dict, origem: tuple, tabela: pd.DataFrame, colunas: list) -> int:
    """Tabela do resumo. `colunas` = [(título, coluna, formato)]. Devolve a linha seguinte à
    última."""
    linha, col = origem
    for i, (titulo, _, _) in enumerate(colunas):
        ws.write(linha, col + i, titulo, f["cab"])
    for j, registro in enumerate(tabela.itertuples(index=False), start=1):
        for i, (_, campo, formato) in enumerate(colunas):
            valor(ws, linha + j, col + i, getattr(registro, campo), f[formato])
    return linha + len(tabela) + 1


def grafico_barras(livro, ws, destino: tuple, dados: tuple, titulo: str) -> int:
    """Barras horizontais de estoque, com altura proporcional ao número de barras. `dados` =
    (primeira linha, última linha, coluna do rótulo, coluna do valor), a partir de 0. Devolve
    quantas linhas do Excel o gráfico ocupa."""
    primeira, ultima, col_nome, col_valor = dados
    altura = max(150, 80 + 32 * (ultima - primeira + 1))
    grafico = livro.add_chart({"type": "bar"})
    grafico.add_series({
        "name": "Estoque (R$)",
        "categories": [ws.get_name(), primeira, col_nome, ultima, col_nome],
        "values": [ws.get_name(), primeira, col_valor, ultima, col_valor],
        "fill": {"color": AZUL}, "gap": 40,
        "data_labels": {"value": True, "num_format": '"R$" #,##0',
                        "font": {"size": 9, "color": TEXTO}},
    })
    grafico.set_title({"name": titulo, "name_font": {"size": 11, "color": AZUL_ESCURO}})
    grafico.set_legend({"none": True})
    grafico.set_y_axis({"reverse": True, "num_font": {"size": 9}})
    grafico.set_x_axis({"visible": False, "major_gridlines": {"visible": False}})
    grafico.set_chartarea({"border": {"color": BORDA}})
    grafico.set_size({"width": 500, "height": altura})
    ws.insert_chart(destino[0], destino[1], grafico)
    return altura // ALTURA_LINHA + 2


def grafico_rosca(livro, ws, destino: tuple, dados: tuple, titulo: str) -> None:
    primeira, ultima, col_nome, col_valor = dados
    grafico = livro.add_chart({"type": "doughnut"})
    grafico.add_series({
        "categories": [ws.get_name(), primeira, col_nome, ultima, col_nome],
        "values": [ws.get_name(), primeira, col_valor, ultima, col_valor],
        "points": [{"fill": {"color": cor}} for cor in COR_MERCADO],
        "data_labels": {"value": True, "font": {"size": 9, "color": "#FFFFFF", "bold": True}},
    })
    grafico.set_title({"name": titulo, "name_font": {"size": 11, "color": AZUL_ESCURO}})
    grafico.set_legend({"position": "bottom", "font": {"size": 9}})
    grafico.set_hole_size(55)
    grafico.set_chartarea({"border": {"color": BORDA}})
    grafico.set_size({"width": 470, "height": 300})
    ws.insert_chart(destino[0], destino[1], grafico)


# ------------------------------------------------------------------ resumos

def _cartoes(livro, ws, quatro: list) -> None:
    """Quatro cartões lado a lado: [(texto, rótulo, cor), ...]."""
    for (texto, rotulo, cor), col in zip(quatro, (0, 2, 5, 7)):
        cartao(livro, ws, (3, col), texto, rotulo, cor)


def _bloco_mercado(livro, ws, f: dict, mercado: pd.DataFrame, linha: int) -> None:
    """A tabela e a rosca 'o que o mercado diz', à direita (colunas F a I)."""
    ws.write(linha, 5, "O que o mercado diz desses itens", f["secao"])
    tabela_pequena(ws, f, (linha + 1, 5), mercado,
                   [("Mercado", "mercado", "txt"), ("Itens", "itens", "int")])
    grafico_rosca(livro, ws, (linha + 7, 5), (linha + 2, linha + 5, 5, 6),
                  "Itens por performance no mercado")


def resumo_comprador(livro, ws, f: dict, dados: dict, contexto: dict) -> None:
    cabecalho(ws, f, "D-LIST  ·  Relatório mensal", contexto["subtitulo"])
    _cartoes(livro, ws, [
        (dados["itens_txt"], "itens sugeridos para a D-LIST", AZUL),
        (dados["estoque_txt"], "estoque parado a custo nesses itens", VERMELHO),
        (dados["venda_txt"], "venda desses itens no ano móvel", DOURADO),
        (dados["pct_txt"], f"dos {dados['analisados_txt']} itens analisados", VERDE),
    ])
    if dados["n_bloqueio"]:
        ws.merge_range(6, 0, 6, ULTIMA_COLUNA, (
            f"{dados['n_bloqueio']} item(ns) já aprovado(s) ainda não foram bloqueados em todas as "
            f"lojas (aba 'Em bloqueio'). Lojas ativas sem estoque para bloquear agora: "
            f"{dados['lojas_bloquear_agora']}."), f["aviso"])
    if dados["lista"].empty:
        ws.merge_range(8, 0, 8, ULTIMA_COLUNA, "Nenhum item da sua carteira foi sugerido para a "
                       "D-LIST neste mês.", f["secao"])
        return
    ws.write(8, 0, "Por bandeira (os totais acima somam as duas)", f["secao"])
    fim_bandeiras = tabela_pequena(ws, f, (9, 0), dados["bandeiras"], [
        ("Bandeira", "bandeira", "txt"), ("Itens", "itens", "int"),
        ("Estoque (R$)", "estoque", "brl"), ("Venda (R$)", "venda", "brl")])
    linha_dep = fim_bandeiras + 1
    ws.write(linha_dep, 0, "Onde estão os itens", f["secao"])
    departamentos = dados["departamentos"]
    fim = tabela_pequena(ws, f, (linha_dep + 1, 0), departamentos, [
        ("Departamento", "departamento", "txt"), ("Itens", "itens", "int"),
        ("Estoque (R$)", "estoque", "brl"), ("Venda (R$)", "venda", "brl")])
    _bloco_mercado(livro, ws, f, dados["mercado"], 8)
    ocupadas = grafico_barras(
        livro, ws, (fim + 1, 0),
        (linha_dep + 2, linha_dep + 1 + len(departamentos), 0, 2),
        "Estoque parado por departamento")
    inicio_top = max(fim + 1 + ocupadas, 9 + 7 + 15 + 1)  # abaixo da rosca também
    _maiores_estoques(ws, f, inicio_top, dados["top"])
    if dados["n_alertas"]:
        ws.write(inicio_top + len(dados["top"]) + 3, 0,
                 f"Atenção: {dados['n_alertas']} item(ns) novo(s) em alerta "
                 "(veja a aba 'Alertas de itens novos').", f["aviso"])


def _maiores_estoques(ws, f: dict, linha: int, top: pd.DataFrame) -> None:
    ws.write(linha, 0, "Maiores estoques parados", f["secao"])
    colunas = [("Produto", "produto", 0, 2), ("Subgrupo", "subgrupo", 3, 5),
               ("Mercado", "mercado_texto", 6, 7), ("Estoque (R$)", "valor_estoque", 8, 8)]
    for titulo, _, primeira, ultima in colunas:
        mesclar(ws, linha + 1, primeira, ultima, titulo, f["cab"])
    for i, registro in enumerate(top.itertuples(index=False), start=2):
        for _, campo, primeira, ultima in colunas:
            formato = f["brl"] if campo == "valor_estoque" else f["txt"]
            mesclar(ws, linha + i, primeira, ultima, getattr(registro, campo), formato)


def resumo_diretor(livro, ws, f: dict, dados: dict, contexto: dict) -> None:
    cabecalho(ws, f, "D-LIST  ·  Visão da diretoria", contexto["subtitulo"])
    _cartoes(livro, ws, [
        (dados["itens_txt"], "itens sugeridos para a D-LIST", AZUL),
        (dados["estoque_txt"], "estoque parado a custo nesses itens", VERMELHO),
        (dados["venda_txt"], "venda desses itens no ano móvel", DOURADO),
        (dados["compradores_txt"], "compradores com itens sugeridos", VERDE),
    ])
    ws.write(8, 0, "Por bandeira", f["secao"])
    tabela_pequena(ws, f, (9, 0), dados["bandeiras"], [
        ("Bandeira", "bandeira", "txt"), ("Itens", "itens", "int"),
        ("Estoque (R$)", "estoque", "brl"), ("Venda (R$)", "venda", "brl")])
    _bloco_mercado(livro, ws, f, dados["mercado"], 8)
    ws.write(14, 0, "Estoque parado por compradores", f["secao"])
    compradores = dados["compradores_top"]
    fim = tabela_pequena(ws, f, (15, 0), compradores, [
        ("Comprador", "comprador", "txt"), ("Itens", "itens", "int"),
        ("Estoque (R$)", "estoque", "brl"), ("Venda (R$)", "venda", "brl")])
    grafico_barras(livro, ws, (fim + 1, 0), (16, 15 + len(compradores), 0, 2),
                   f"Estoque parado: os {len(compradores)} maiores compradores")


# ------------------------------------------------------------------ visão geral

def aba_visao_geral(livro, f: dict, dados: dict, contexto: dict) -> None:
    """A visão sistêmica: do total de itens até a D-LIST, com os quadrantes em gráfico."""
    ws = livro.add_worksheet("Visão geral")
    pagina(ws, uma_pagina=True)
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 62)
    ws.set_column(1, 2, 16)
    ws.set_column(3, 3, 3)
    ws.merge_range(0, 0, 0, 8, "D-LIST  ·  Visão geral da análise", f["titulo"])
    ws.merge_range(1, 0, 1, 8, contexto["subtitulo"], f["subtitulo"])
    ws.set_row(0, 38)
    ws.merge_range(3, 0, 3, 8, resumo_em_frase(dados["funil"]), f["texto"])
    ws.set_row(3, 34)
    ws.write(5, 0, "Do total de itens até a lista de D-LIST", f["secao"])
    etapas = dados["funil_tabela"]
    fim = tabela_pequena(ws, f, (6, 0), etapas, [
        ("Etapa", "etapa", "txt"), ("Itens", "itens", "int"),
        ("% dos itens analisados", "pct", "pct")])
    primeiro = next(i for i, e in enumerate(etapas["etapa"]) if e.strip().startswith("Estrela"))
    grafico = livro.add_chart({"type": "column"})
    grafico.add_series({
        "categories": [ws.get_name(), 7 + primeiro, 0, 7 + primeiro + 3, 0],
        "values": [ws.get_name(), 7 + primeiro, 1, 7 + primeiro + 3, 1],
        "points": [{"fill": {"color": cor}} for cor in (VERDE, AZUL, DOURADO, VERMELHO)],
        "gap": 60, "data_labels": {"value": True, "num_format": "#,##0",
                                   "font": {"size": 10, "color": TEXTO}},
    })
    grafico.set_title({"name": "Itens analisados por quadrante",
                       "name_font": {"size": 11, "color": AZUL_ESCURO}})
    grafico.set_legend({"none": True})
    grafico.set_y_axis({"visible": False, "major_gridlines": {"visible": False}})
    grafico.set_chartarea({"border": {"color": BORDA}})
    grafico.set_size({"width": 480, "height": 300})
    ws.insert_chart(5, 4, grafico)
    if "funil_bandeiras" in dados:
        ws.write(fim + 1, 0, "Por bandeira", f["secao"])
        colunas = [("Bandeira", "bandeira", "txt"), ("Itens no sortimento", "total", "int"),
                   ("Itens analisados", "analisados", "int")]
        colunas += [(rotulo, chave, "int") for chave, rotulo in ROTULO_QUADRANTE.items()]
        colunas.append(("Na lista de D-LIST", "na_dlist", "int"))
        ws.set_column(1, 8, 16)
        fim = tabela_pequena(ws, f, (fim + 2, 0), dados["funil_bandeiras"], colunas)
    if dados.get("funil_previo") is not None:
        ws.write(fim + 1, 0, "Antes da análise: de onde vêm os itens", f["secao"])
        tabela_pequena(ws, f, (fim + 2, 0), dados["funil_previo"], [
            ("Etapa", "etapa", "txt"), ("Itens que sobram", "itens", "int"),
            ("Saíram nesta etapa", "sairam", "int")])


# ------------------------------------------------------------------ abas de tabelas

def _formatar_itens(livro, ws, titulos: list, ultima: int) -> None:
    """Cores da lista: decil, curva, mercado, barras de estoque e 'abaixo do subgrupo'."""
    def faixa(titulo):
        col = titulos.index(titulo)
        return 2, col, ultima, col

    for decil in range(1, 11):
        ws.conditional_format(*faixa("Decil"), {
            "type": "cell", "criteria": "==", "value": decil,
            "format": livro.add_format({"bg_color": PALETA_DECIL[decil - 1], "bold": True,
                                        "align": "center", "font_color": "#000000"})})
    for letra, cor in (("A", "#C6EFCE"), ("B", "#FFEB9C"), ("C", "#FFC7CE")):
        ws.conditional_format(*faixa("Curva ABC"), {
            "type": "cell", "criteria": "==", "value": f'"{letra}"',
            "format": livro.add_format({"bg_color": cor, "bold": True, "align": "center"})})
    for trecho, cor in (("Boa", "#C6EFCE"), ("razoável", "#FFEB9C"), ("Baixa", "#FFC7CE"),
                        ("Sem dado", "#EDEDED")):
        ws.conditional_format(*faixa("Mercado"), {
            "type": "text", "criteria": "containing", "value": trecho,
            "format": livro.add_format({"bg_color": cor})})
    ws.conditional_format(*faixa("Estoque (R$ a custo)"),
                          {"type": "data_bar", "bar_color": AZUL, "bar_solid": True})
    vermelho = livro.add_format({"font_color": VERMELHO, "bold": True})
    for item, subgrupo in (("Venda mediana/mês (R$)", "Venda mediana/mês do subgrupo (R$)"),
                           ("Unid. mediana/mês", "Unid. mediana/mês do subgrupo"),
                           ("Margem % (ano móvel)", "Margem % do subgrupo")):
        eu = xl_rowcol_to_cell(2, titulos.index(item))
        ele = xl_rowcol_to_cell(2, titulos.index(subgrupo))
        ws.conditional_format(*faixa(item), {
            "type": "formula", "criteria": f"={eu}<{ele}", "format": vermelho})


def aba_itens(livro, f: dict, nome: str, tabela: pd.DataFrame, nota: str) -> None:
    """A lista de itens, com filtro, cabeçalho fixo e cores."""
    ws = livro.add_worksheet(nome)
    pagina(ws, repetir_linha=1)
    ws.write(0, 0, nota, f["aviso"])
    ws.set_row(1, 44)
    titulos = list(tabela.columns)
    for col, titulo in enumerate(titulos):
        formato, largura = COLUNAS_ITENS[titulo]
        ws.set_column(col, col, largura)
        ws.write(1, col, titulo, f["cab"])
        for linha, dado in enumerate(tabela[titulo], start=2):
            valor(ws, linha, col, dado, f[formato])
    if tabela.empty:
        ws.write(2, 0, "Nenhum item sugerido neste mês.", f["aviso"])
        return
    ws.autofilter(1, 0, len(tabela) + 1, len(titulos) - 1)
    ws.freeze_panes(2, titulos.index("Produto") + 1)
    _formatar_itens(livro, ws, titulos, len(tabela) + 1)


def aba_bloqueio(livro, f: dict, tabela: pd.DataFrame) -> None:
    """Itens já aprovados para a D-LIST que ainda estão ativos em alguma loja."""
    ws = livro.add_worksheet("Em bloqueio")
    pagina(ws, repetir_linha=1)
    ws.write(0, 0, "Itens JÁ APROVADOS (comprador e gerente) que ainda não foram bloqueados em "
                   "todas as lojas. Não são sugestões novas. Lojas ativas SEM estoque devem ser "
                   "bloqueadas agora.", f["aviso"])
    colunas = [("Bandeira", "txt", 11), ("Departamento", "txt", 20), ("Subgrupo", "txt", 24),
               ("Código", "txt", 10), ("Produto", "txt", 44), ("Aprovado em", "txt", 12),
               ("Lojas ativas (falta bloquear)", "int", 14),
               ("Ativas sem estoque: bloquear agora", "int", 16), ("Estoque (un.)", "int", 12),
               ("Estoque (R$ a custo)", "brl", 14)]
    ws.set_row(1, 44)
    for col, (titulo, formato, largura) in enumerate(colunas):
        ws.set_column(col, col, largura)
        ws.write(1, col, titulo, f["cab"])
        for linha, dado in enumerate(tabela[titulo], start=2):
            valor(ws, linha, col, dado, f[formato])
    if len(tabela):
        ws.autofilter(1, 0, len(tabela) + 1, len(colunas) - 1)
        ws.freeze_panes(2, 5)
        ws.conditional_format(2, 7, len(tabela) + 1, 7, {
            "type": "cell", "criteria": ">", "value": 0,
            "format": livro.add_format({"bg_color": "#FF9C9C", "bold": True})})


def aba_alertas(livro, f: dict, alertas: pd.DataFrame, com_responsavel: bool) -> None:
    ws = livro.add_worksheet("Alertas de itens novos")
    pagina(ws, repetir_linha=1)
    ws.write(0, 0, "Itens ainda em maturação (menos de 90 dias de venda) que já estão entre os "
                   "25% piores do subgrupo. É um aviso, não é sugestão de D-LIST.", f["aviso"])
    colunas = [("Bandeira", "bandeira", 11, "txt"), ("Código", "cod_produto", 10, "txt"),
               ("Produto", "produto", 44, "txt"), ("Subgrupo", "subgrupo", 24, "txt"),
               ("Primeira venda", "primeira_venda", 14, "data"),
               ("O que o sistema viu", "alerta_motivo", 90, "txt")]
    if com_responsavel:
        colunas.insert(1, ("Comprador", "comprador", 22, "txt"))
    ws.set_row(1, 30)
    for col, (titulo, campo, largura, formato) in enumerate(colunas):
        ws.set_column(col, col, largura)
        ws.write(1, col, titulo, f["cab"])
        for linha, dado in enumerate(alertas[campo], start=2):
            valor(ws, linha, col, dado, f[formato])
    if alertas.empty:
        ws.write(2, 0, "Nenhum alerta neste mês.", f["aviso"])
    else:
        ws.autofilter(1, 0, len(alertas) + 1, len(colunas) - 1)
        ws.freeze_panes(2, 0)


def aba_por(livro, f: dict, nome: str, rotulo: str, tabela: pd.DataFrame) -> None:
    """Uma linha por comprador (ou departamento): itens sugeridos, analisados e estoque."""
    ws = livro.add_worksheet(nome)
    pagina(ws, repetir_linha=0)
    ws.set_column(0, 0, 32)
    ws.set_column(1, 6, 16)
    ws.set_row(0, 44)
    tabela_pequena(ws, f, (0, 0), tabela, [
        (rotulo, "chave", "txt"), ("Itens sugeridos", "itens", "int"),
        ("Itens analisados", "analisados", "int"), ("% sugerido", "pct", "pct"),
        ("Estoque parado (R$)", "estoque", "brl"), ("Venda no ano móvel (R$)", "venda", "brl"),
        ("Alertas de itens novos", "alertas", "int")])
    if len(tabela):
        ws.conditional_format(1, 4, len(tabela), 4,
                              {"type": "data_bar", "bar_color": AZUL, "bar_solid": True})
    ws.freeze_panes(1, 1)


def aba_como_ler(livro, f: dict, contexto: dict) -> None:
    ws = livro.add_worksheet("Como ler")
    pagina(ws)
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 30)
    ws.set_column(1, 1, 110)
    ws.set_row(0, 34)
    ws.merge_range(0, 0, 0, 1, "Como ler este relatório", f["titulo"])
    linhas = COMO_LER + [
        ("Período dos dados internos", f"Ano móvel: {contexto['periodo']['ano_movel']}. As "
         f"variações comparam com {contexto['periodo']['ano_anterior']}."),
        ("Período do mercado", contexto["mercado"]),
    ]
    if contexto.get("estoque"):
        linhas.append(("Estoque", f"{contexto['estoque']}. Itens bloqueados depois dessa data "
                       "ainda podem aparecer como ativos."))
    for i, (rotulo, texto) in enumerate(linhas, start=2):
        ws.set_row(i, 48 if len(texto) > 130 else 32)
        ws.write(i, 0, rotulo, f["negrito"])
        ws.write(i, 1, texto, f["texto"])


# ------------------------------------------------------------------ arquivos completos

def escrever_comprador(arquivo, dados: dict, contexto: dict) -> None:
    livro = xlsxwriter.Workbook(arquivo)
    f = formatos(livro)
    resumo_comprador(livro, livro.add_worksheet("Resumo"), f, dados, contexto)
    aba_visao_geral(livro, f, dados, contexto)
    aba_itens(livro, f, "Itens D-LIST", dados["tabela_itens"],
              f"Comprador: {contexto['nome']}  ·  do maior para o menor estoque parado. "
              "Use os filtros dos cabeçalhos.")
    if dados["n_bloqueio"]:
        aba_bloqueio(livro, f, dados["tabela_bloqueio"])
    aba_alertas(livro, f, dados["alertas"], com_responsavel=False)
    aba_como_ler(livro, f, contexto)
    livro.close()


def escrever_diretor(arquivo, dados: dict, contexto: dict) -> None:
    livro = xlsxwriter.Workbook(arquivo)
    f = formatos(livro)
    resumo_diretor(livro, livro.add_worksheet("Resumo"), f, dados, contexto)
    aba_visao_geral(livro, f, dados, contexto)
    aba_por(livro, f, "Por comprador", "Comprador", dados["por_comprador"])
    aba_por(livro, f, "Por departamento", "Departamento", dados["por_departamento"])
    aba_itens(livro, f, "Todos os itens", dados["tabela_itens"],
              "Todos os itens da D-LIST (Rede Top e Preceiro), do maior para o menor estoque "
              "parado.")
    aba_alertas(livro, f, dados["alertas"], com_responsavel=True)
    aba_como_ler(livro, f, contexto)
    livro.close()
