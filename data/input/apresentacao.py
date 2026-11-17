#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gerador de apresentação de Oportunidades por comprador, construído em cima
do TEMPLATE OFICIAL da empresa (config.CAMINHO_TEMPLATE_PPTX).

Porte de um gerador já usado em outro projeto: a lógica de desenho e de
reaproveitamento do template (duplicação do slide-molde via XML) é a mesma,
só a camada de dados muda — aqui os dados já chegam prontos do pipeline
(main_analise.py), em vez de serem lidos de uma planilha solta.

Como o template é usado:
    Slide 1 — capa fixa do template. Só o Título e o Subtítulo são
              preenchidos; nada mais é adicionado.
    Slide 2 — mantido exatamente como está no template. Nunca é alterado.
    Slide 3 — é o "molde" de conteúdo. O primeiro bloco de conteúdo é
              escrito nele; para cada bloco adicional, o slide 3 é
              duplicado (preservando 100% da formatação original) e
              inserido antes do slide de encerramento.
    Último slide — o "Obrigado" do template. Mantido como está, sempre
              no final, não importa quantos slides de conteúdo existam.
"""

import os
import re
import shutil
import tempfile
import unicodedata
import zipfile

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_TICK_MARK

import config
import analise

# ============================================================================
# 1. IDENTIDADE VISUAL — extraída do template_oficial.pptx (não inventada)
# ============================================================================

AZUL_MARCA = RGBColor(0x00, 0x82, 0xC8)     # faixa de título do slide 3
DOURADO_MARCA = RGBColor(0xF9, 0xB0, 0x00)  # do logo — usado para oportunidade (R$)
VERMELHO_MARCA = RGBColor(0xD5, 0x16, 0x1D)  # do logo — usado para queda
VERDE = RGBColor(0x1E, 0x7A, 0x4C)          # crescimento (convenção financeira)
CARD = RGBColor(0xF3, 0xF7, 0xFB)
BORDER = RGBColor(0xDC, 0xE6, 0xF0)
TEXT = RGBColor(0x20, 0x2A, 0x36)
MUTED = RGBColor(0x62, 0x72, 0x84)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_H = "Open Sans"   # mesma fonte de título usada no template
FONT_B = "Calibri"     # mesma fonte de corpo usada no template

# Retângulo branco do slide 3 (a "moldura" de conteúdo) — extraído do arquivo
RET_X, RET_Y, RET_W, RET_H = 0.17, 1.11, 12.98, 6.26

# Área útil DENTRO do retângulo, com respiro nas bordas
CONT_X0 = 0.5
CONT_Y0 = 1.55
CONT_X1 = RET_X + RET_W - 0.35
CONT_Y1 = RET_Y + RET_H - 0.3
CONT_LARG = CONT_X1 - CONT_X0
CONT_ALT = CONT_Y1 - CONT_Y0

MAX_LINHAS_RANKING = 12

# Tabelas de "Oportunidades"/"Destaques Positivos" mostram TODAS as
# categorias do comprador (não só o Top 10 que vai pro e-mail). A fonte/
# altura de linha encolhe dinamicamente até um piso legível; só pagina em
# mais de um slide se nem no piso a lista inteira couber (válvula de
# segurança para os compradores com dezenas de categorias).
ALT_LINHA_MAX = 0.42
# 0.19in não é fisicamente suficiente pra uma linha de texto de 8pt + as
# margens da célula (0.04in em cima/embaixo) - o PowerPoint precisa de uns
# 0.21in pra isso, então uma tabela calculada com o piso antigo forçava o
# PowerPoint a auto-crescer a altura de CADA linha, e a tabela inteira
# acabava vazando pra fora do slide (bug visto com compradores de muitas
# categorias, como o Sonemar Lotti). 0.23in dá uma folga real.
ALT_LINHA_MIN = 0.23
# Reserva de segurança (além da margem inferior do container) e o "+1" da
# linha de cabeçalho (que também ocupa altura, mas não é um item da
# lista) - sem contar os dois, o cálculo de quantos itens cabem numa
# página só ficava certo "por acaso" pra listas pequenas.
_RESERVA_TABELA_SECAO = 0.25
MAX_LINHAS_TABELA_SECAO = int((CONT_ALT - _RESERVA_TABELA_SECAO) // ALT_LINHA_MIN) - 1

# Tabela de "Competitividade": a coluna Item tem 2 parágrafos por célula
# (nome do produto + código de barras, sempre juntos) - o PowerPoint
# auto-cresce a altura da linha pra caber os 2 parágrafos, então (diferente
# das outras tabelas) não dá pra encolher livremente: usa altura FIXA,
# generosa o bastante pra 2 linhas de texto sempre couberem, em vez de
# calcular dinamicamente com base na quantidade de linhas.
ALT_LINHA_PRODUTO = 0.46
MAX_LINHAS_TABELA_PRODUTO = int((CONT_ALT - 0.1) // ALT_LINHA_PRODUTO)
# Nomes de produto da Nielsen podem ser bem longos - trunca pra garantir
# que o nome nunca precise de mais de 1 linha (senão o auto-grow do
# PowerPoint estoura a altura fixa acima).
TAM_MAX_NOME_PRODUTO = 46


def _tam_para_altura(alt_linha):
    # Cada limiar deixa uma folga real acima do mínimo físico da fonte
    # (tamanho*1.2/72 + 0.08in de margem de célula), pro PowerPoint nunca
    # precisar auto-crescer a linha além do que foi calculado.
    if alt_linha >= 0.34:
        return 10.5
    if alt_linha >= 0.28:
        return 10
    if alt_linha >= 0.26:
        return 9
    return 8


def _paginar(lista, tamanho):
    return [lista[i:i + tamanho] for i in range(0, len(lista), tamanho)] or [[]]


# ============================================================================
# 2. HELPERS DE FORMATAÇÃO E DESENHO
# ============================================================================


def brl(v):
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "@").replace(".", ",").replace("@", ".")


def brl_sinal(v):
    """Valor de oportunidade: NEGATIVO sempre mostra o sinal de menos
    ("- R$ X") — é dinheiro que a rede está deixando na mesa. Valor
    positivo (destaque positivo) não leva sinal, só "R$ X"."""
    return f"- {brl(abs(v))}" if v < 0 else brl(v)


def num(v, casas=1, sinal=False):
    fmt = f"{{:+.{casas}f}}" if sinal else f"{{:.{casas}f}}"
    return fmt.format(v).replace(".", ",")


def pct(v):
    return num(v, sinal=True) + "%"


def cor_var(v):
    return VERDE if v >= 0 else VERMELHO_MARCA


def slug(texto):
    """Normaliza um nome (comprador, canal) pra um pedaço de nome de
    arquivo seguro: sem acento, minúsculo, espaços viram underscore."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-zA-Z0-9]+", "_", texto).strip("_")
    return texto.lower()


def definir_texto(shape, novo_texto):
    """Troca o texto de um shape preservando a formatação original do
    primeiro run (fonte, tamanho, cor, negrito) — nunca usa
    text_frame.text = ..., que apagaria a formatação do template.
    """
    p = shape.text_frame.paragraphs[0]
    if p.runs:
        p.runs[0].text = novo_texto
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run().text = novo_texto


def definir_titulo(slide, texto_titulo):
    """Título do slide de conteúdo (shape "CaixaDeTexto 3") - encolhe a
    fonte conforme o texto cresce, porque vários títulos são montados
    dinamicamente (nome de categoria/comprador + sufixo) e podem passar do
    tamanho pensado pro template (30pt), quebrando linha e sobrepondo o
    conteúdo logo abaixo."""
    shape = por_nome(slide, "CaixaDeTexto 3")
    n = len(texto_titulo)
    if n <= 22:
        tam = 30
    elif n <= 32:
        tam = 24
    elif n <= 45:
        tam = 19
    else:
        tam = 15
    p = shape.text_frame.paragraphs[0]
    if p.runs:
        p.runs[0].text = texto_titulo
        p.runs[0].font.size = Pt(tam)
        for r in p.runs[1:]:
            r.text = ""
    else:
        r = p.add_run()
        r.text = texto_titulo
        r.font.size = Pt(tam)


def por_nome(slide, nome):
    for sh in slide.shapes:
        if sh.name == nome:
            return sh
    raise KeyError(f"Shape '{nome}' não encontrado neste slide do template.")


def retangulo(slide, x, y, cx, cy, cor, raio=None, borda=None):
    forma = MSO_SHAPE.ROUNDED_RECTANGLE if raio is not None else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(forma, Inches(x), Inches(y), Inches(cx), Inches(cy))
    sh.fill.solid()
    sh.fill.fore_color.rgb = cor
    if borda is not None:
        sh.line.color.rgb = borda
        sh.line.width = Pt(1)
    else:
        sh.line.fill.background()
    if raio is not None:
        sh.adjustments[0] = raio
    sh.shadow.inherit = False
    sh.text_frame.text = ""
    return sh


def texto(slide, x, y, cx, cy, conteudo, tam=14, cor=TEXT, negrito=False,
          fonte=FONT_B, alinha=PP_ALIGN.LEFT, italico=False, espaco=1.0,
          ancora=MSO_ANCHOR.TOP):
    caixa = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(cx), Inches(cy))
    tf = caixa.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ancora
    linhas = conteudo if isinstance(conteudo, list) else [conteudo]
    for i, linha in enumerate(linhas):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = alinha
        p.line_spacing = espaco
        r = p.add_run()
        r.text = linha
        r.font.size = Pt(tam)
        r.font.bold = negrito
        r.font.italic = italico
        r.font.name = fonte
        r.font.color.rgb = cor
    return caixa


def estilizar_celula(cel, txt, tam=11, cor=TEXT, negrito=False, fundo=None,
                     alinha=PP_ALIGN.LEFT):
    cel.margin_left = Inches(0.12)
    cel.margin_right = Inches(0.12)
    cel.margin_top = Inches(0.04)
    cel.margin_bottom = Inches(0.04)
    cel.vertical_anchor = MSO_ANCHOR.MIDDLE
    if fundo is not None:
        cel.fill.solid()
        cel.fill.fore_color.rgb = fundo
    else:
        cel.fill.background()
    tf = cel.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = alinha
    r = p.add_run()
    r.text = txt
    r.font.size = Pt(tam)
    r.font.bold = negrito
    r.font.name = FONT_B
    r.font.color.rgb = cor


def estilizar_celula_produto(cel, nome, codigo_barras, tam=9, fundo=None):
    """Célula de tabela pra um item de SKU: nome do produto na primeira
    linha, código de barras (menor, muted) na segunda - regra da
    diretoria: todo item de SKU vem acompanhado do código de barras.

    O nome é truncado (TAM_MAX_NOME_PRODUTO) pra garantir 1 linha só -
    a altura de linha da tabela é FIXA (ALT_LINHA_PRODUTO), então um nome
    que quebrasse em 2 linhas estouraria a altura da linha e vazaria pra
    fora do slide (bug já visto antes com altura calculada dinamicamente)."""
    if len(nome) > TAM_MAX_NOME_PRODUTO:
        nome = nome[:TAM_MAX_NOME_PRODUTO - 1].rstrip() + "…"
    cel.margin_left = Inches(0.12)
    cel.margin_right = Inches(0.12)
    cel.margin_top = Inches(0.04)
    cel.margin_bottom = Inches(0.04)
    cel.vertical_anchor = MSO_ANCHOR.MIDDLE
    if fundo is not None:
        cel.fill.solid()
        cel.fill.fore_color.rgb = fundo
    else:
        cel.fill.background()
    tf = cel.text_frame
    tf.word_wrap = False
    r1 = tf.paragraphs[0].add_run()
    r1.text = nome
    r1.font.size = Pt(tam)
    r1.font.name = FONT_B
    r1.font.color.rgb = TEXT
    p2 = tf.add_paragraph()
    r2 = p2.add_run()
    r2.text = f"Cód. {codigo_barras}"
    r2.font.size = Pt(max(tam - 2, 7))
    r2.font.name = FONT_B
    r2.font.color.rgb = MUTED


def estilizar_grafico(chart, cor_serie, formato="#,##0", tam_rotulo=10):
    chart.has_title = False
    chart.has_legend = False
    plot = chart.plots[0]
    plot.gap_width = 55
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = formato
    dl.number_format_is_linked = False
    dl.font.size = Pt(tam_rotulo)
    dl.font.bold = True
    dl.font.name = FONT_B
    dl.font.color.rgb = TEXT
    serie = chart.series[0]
    serie.format.fill.solid()
    serie.format.fill.fore_color.rgb = cor_serie
    for eixo in (chart.category_axis, chart.value_axis):
        eixo.tick_labels.font.size = Pt(10)
        eixo.tick_labels.font.name = FONT_B
        eixo.tick_labels.font.color.rgb = MUTED
        eixo.major_tick_mark = XL_TICK_MARK.NONE
        eixo.minor_tick_mark = XL_TICK_MARK.NONE
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.visible = False
    chart.category_axis.format.line.color.rgb = BORDER


# ============================================================================
# 3. MONTAGEM DO ESQUELETO (duplica o slide 3 quantas vezes for preciso)
# ============================================================================


def _contar_slides_necessarios(dados):
    """Quantos slides de conteúdo o relatório vai precisar, na ordem em
    que serão preenchidos."""
    paginas_oportunidades = len(_paginar(dados["categorias"], MAX_LINHAS_TABELA_SECAO))
    paginas_positivos = len(_paginar(dados["positivos"], MAX_LINHAS_TABELA_SECAO))
    paginas_competitividade = len(_paginar(dados.get("competitividade", []), MAX_LINHAS_TABELA_PRODUTO))
    tem_prioridade = 1 if dados["categorias"] else 0
    tem_padrao_mercado = 1 if dados.get("padrao_mercado") else 0
    # resumo(1) + oportunidades(N) + prioridade(0 ou 1) + ações em SKU(0 ou 1)
    # + padrão de mercado(0 ou 1) + positivos(N) + marcas oportunidades(1)
    # + marcas positivas(1) + competitividade(N)
    return (1 + paginas_oportunidades + tem_prioridade + tem_prioridade + tem_padrao_mercado
           + paginas_positivos + 1 + 1 + paginas_competitividade)


def _prox_indice_arquivo(pasta_slides):
    """Próximo número de slideN.xml livre (olhando os arquivos que já existem)."""
    nums = []
    for f in os.listdir(pasta_slides):
        m = re.match(r"slide(\d+)\.xml$", f)
        if m:
            nums.append(int(m.group(1)))
    return max(nums) + 1 if nums else 1


def _prox_rid(rels_xml):
    ids = [int(m) for m in re.findall(r'Id="rId(\d+)"', rels_xml)]
    return max(ids) + 1 if ids else 1


def _prox_sldid(presentation_xml):
    ids = [int(m) for m in re.findall(r'<p:sldId id="(\d+)"', presentation_xml)]
    return (max(ids) + 1) if ids else 256


def _rid_do_slide(unpacked, numero):
    """Acha o r:id (dentro de presentation.xml.rels) que aponta pro slideN.xml."""
    prels_path = os.path.join(unpacked, "ppt", "_rels", "presentation.xml.rels")
    with open(prels_path, encoding="utf-8") as f:
        prels = f.read()
    m = re.search(rf'Id="(rId\d+)"[^>]*Target="slides/slide{numero}\.xml"', prels)
    if not m:
        raise RuntimeError(f"Não encontrei slide{numero}.xml nas relações da apresentação.")
    return m.group(1)


def _duplicar_slide(unpacked, origem_num, apos_rid):
    """Duplica ppt/slides/slide{origem_num}.xml preservando 100% a
    formatação (cópia binária do XML) e registra tudo que o pacote OOXML
    exige: content type, relacionamento e posição na lista de slides —
    logo depois do slide cujo r:id é `apos_rid`.

    Devolve o r:id do slide recém-criado, para encadear a duplicação
    seguinte (inserir sempre depois do último criado).
    """
    slides_dir = os.path.join(unpacked, "ppt", "slides")
    novo_num = _prox_indice_arquivo(slides_dir)

    origem_xml = os.path.join(slides_dir, f"slide{origem_num}.xml")
    destino_xml = os.path.join(slides_dir, f"slide{novo_num}.xml")
    shutil.copyfile(origem_xml, destino_xml)

    origem_rels = os.path.join(slides_dir, "_rels", f"slide{origem_num}.xml.rels")
    destino_rels = os.path.join(slides_dir, "_rels", f"slide{novo_num}.xml.rels")
    if os.path.exists(origem_rels):
        shutil.copyfile(origem_rels, destino_rels)

    # [Content_Types].xml — registra o novo slide como parte válida do pacote
    ct_path = os.path.join(unpacked, "[Content_Types].xml")
    with open(ct_path, encoding="utf-8") as f:
        ct = f.read()
    override = (f'<Override PartName="/ppt/slides/slide{novo_num}.xml" '
               'ContentType="application/vnd.openxmlformats-officedocument.'
               'presentationml.slide+xml"/>')
    ct = ct.replace("</Types>", override + "</Types>")
    with open(ct_path, "w", encoding="utf-8") as f:
        f.write(ct)

    # ppt/_rels/presentation.xml.rels — cria o relacionamento pro novo slide
    prels_path = os.path.join(unpacked, "ppt", "_rels", "presentation.xml.rels")
    with open(prels_path, encoding="utf-8") as f:
        prels = f.read()
    novo_rid = f"rId{_prox_rid(prels)}"
    rel = (f'<Relationship Id="{novo_rid}" Type="http://schemas.openxmlformats.org/'
           f'officeDocument/2006/relationships/slide" Target="slides/slide{novo_num}.xml"/>')
    prels = prels.replace("</Relationships>", rel + "</Relationships>")
    with open(prels_path, "w", encoding="utf-8") as f:
        f.write(prels)

    # ppt/presentation.xml — insere na <p:sldIdLst>, logo após apos_rid
    pres_path = os.path.join(unpacked, "ppt", "presentation.xml")
    with open(pres_path, encoding="utf-8") as f:
        pres = f.read()
    novo_sldid = _prox_sldid(pres)
    novo_elem = f'<p:sldId id="{novo_sldid}" r:id="{novo_rid}"/>'
    marcador = f'r:id="{apos_rid}"/>'
    idx = pres.find(marcador)
    if idx == -1:
        raise RuntimeError(
            f"Não encontrei o slide de referência ({apos_rid}) em presentation.xml"
        )
    pos_insercao = idx + len(marcador)
    pres = pres[:pos_insercao] + novo_elem + pres[pos_insercao:]
    with open(pres_path, "w", encoding="utf-8") as f:
        f.write(pres)

    return novo_rid


def _montar_esqueleto(template_path, n_conteudo, saida_path):
    """Copia o template e duplica o slide 3 (n_conteudo - 1) vezes, sempre
    inserindo antes do slide de encerramento — preservando a formatação
    original do slide 3 em cada cópia."""
    with tempfile.TemporaryDirectory() as tmp:
        unpacked = os.path.join(tmp, "unpacked")
        with zipfile.ZipFile(template_path) as z:
            z.extractall(unpacked)

        apos_rid = _rid_do_slide(unpacked, 3)
        for _ in range(n_conteudo - 1):
            apos_rid = _duplicar_slide(unpacked, origem_num=3, apos_rid=apos_rid)

        if os.path.exists(saida_path):
            os.remove(saida_path)
        with zipfile.ZipFile(saida_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for raiz, _, arquivos in os.walk(unpacked):
                for nome in arquivos:
                    caminho_abs = os.path.join(raiz, nome)
                    caminho_rel = os.path.relpath(caminho_abs, unpacked)
                    zout.write(caminho_abs, caminho_rel)


# ============================================================================
# 4. SLIDES DE CONTEÚDO (cada função desenha DENTRO de um slide já existente)
# ============================================================================


def preencher_capa(slide, dados):
    # Nome do comprador na capa - fonte do template é grande (54pt) pensada
    # pra nomes curtos; comprador com nome longo (ex.: "Marlon Luis Dos
    # Santos", "Elisa Henkels - Almoxarifado") quebrava em 2 linhas e
    # sobrepunha o subtítulo logo abaixo, que já começa colado no fim da
    # caixa do título.
    shape_titulo = por_nome(slide, "CaixaDeTexto 2")
    nome = dados["cliente"]
    n = len(nome)
    if n <= 16:
        tam = 54
    elif n <= 22:
        tam = 40
    elif n <= 28:
        tam = 32
    else:
        tam = 26
    p = shape_titulo.text_frame.paragraphs[0]
    if p.runs:
        p.runs[0].text = nome
        p.runs[0].font.size = Pt(tam)
        for r in p.runs[1:]:
            r.text = ""
    else:
        r = p.add_run()
        r.text = nome
        r.font.size = Pt(tam)

    definir_texto(por_nome(slide, "CaixaDeTexto 3"), dados["periodo"])


def preencher_resumo(slide, dados):
    definir_titulo(slide, "Resumo Executivo")

    gap = dados["var_grupo_total"] - dados["var_mercado_total"]
    kpis = [
        (pct(dados["var_grupo_total"]), dados["grupo"], VERDE if dados["var_grupo_total"] >= 0 else VERMELHO_MARCA),
        (pct(dados["var_mercado_total"]), "Mercado", AZUL_MARCA),
        (f"{num(gap, sinal=True)} p.p.", "Gap vs. Benchmark", VERMELHO_MARCA if gap < 0 else VERDE),
        (brl_sinal(dados["oportunidade_cesta"]), "Resultado vs. Mercado (Cesta)",
         VERDE if dados["oportunidade_cesta"] >= 0 else DOURADO_MARCA),
    ]
    larg = (CONT_LARG - 0.3 * 3) / 4
    x = CONT_X0
    for valor, rot, cor in kpis:
        retangulo(slide, x, CONT_Y0, larg, 1.35, CARD, raio=0.08, borda=BORDER)
        tam = 20 if "R$" in valor else 25
        texto(slide, x + 0.22, CONT_Y0 + 0.2, larg - 0.44, 0.5, valor, tam=tam,
              cor=cor, negrito=True, fonte=FONT_H)
        texto(slide, x + 0.22, CONT_Y0 + 0.85, larg - 0.44, 0.4, rot, tam=10.5,
              cor=TEXT, negrito=True)
        x += larg + 0.3

    total_categorias = len(dados["categorias"]) + len(dados["positivos"])
    resultado_cesta = "um ganho" if dados["oportunidade_cesta"] >= 0 else "uma perda"
    y2 = CONT_Y0 + 1.35 + 0.4
    texto(slide, CONT_X0, y2, CONT_LARG, 0.3, "DIAGNÓSTICO", tam=11,
          cor=DOURADO_MARCA, negrito=True)
    texto(slide, CONT_X0, y2 + 0.4, CONT_LARG, 2.0,
          [f"A {dados['grupo']} teve variação de {num(dados['var_grupo_total'], sinal=True)}% "
           f"enquanto o mercado variou {num(dados['var_mercado_total'], sinal=True)}% nas mesmas "
           f"categorias — {resultado_cesta} de {brl_sinal(dados['oportunidade_cesta'])} na cesta "
           "toda em relação ao que a receita seria se tivesse acompanhado o mercado.",
           "",
           f"De {total_categorias} categorias analisadas, {len(dados['positivos'])} performam acima "
           f"ou em linha com o mercado e {len(dados['categorias'])} têm oportunidade — juntas, essas "
           f"categorias somam {brl_sinal(dados['oportunidade_total'])} em potencial de recuperação."],
          tam=12.5, cor=TEXT, espaco=1.25)


def preencher_tabela_secao(slide, titulo_base, categorias_pagina, parte, total_partes):
    """
    Tabela cheia (Categoria/Grupo/Mercado/Oportunidade) para UMA página de
    uma seção (Oportunidades ou Destaques Positivos). Usada tanto pro caso
    comum (lista inteira cabe numa página só, fonte ajustada dinamicamente)
    quanto pro caso extremo (lista grande, paginada pelo chamador).
    """
    titulo = titulo_base
    if total_partes > 1:
        titulo += f" ({parte} de {total_partes})"
    definir_titulo(slide, titulo)

    if not categorias_pagina:
        texto(slide, CONT_X0, CONT_Y0, CONT_LARG, 0.4,
              "Nenhuma categoria nesta seção.", tam=12, cor=MUTED, italico=True)
        return

    linhas = len(categorias_pagina) + 1
    alt_linha = max(ALT_LINHA_MIN, min(ALT_LINHA_MAX, (CONT_ALT - _RESERVA_TABELA_SECAO) / linhas))
    tam = _tam_para_altura(alt_linha)

    tab = slide.shapes.add_table(linhas, 4, Inches(CONT_X0), Inches(CONT_Y0),
                                 Inches(CONT_LARG), Inches(alt_linha * linhas)).table
    for col, fr in zip(tab.columns, (0.42, 0.18, 0.19, 0.21)):
        col.width = Inches(CONT_LARG * fr)
    for j, h in enumerate(["Categoria", "Grupo", "Mercado", "Oportunidade"]):
        estilizar_celula(tab.cell(0, j), h, tam=min(tam + 0.5, 10.5), cor=WHITE,
                         negrito=True, fundo=AZUL_MARCA,
                         alinha=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
    for i, c in enumerate(categorias_pagina, start=1):
        tab.rows[i].height = Inches(alt_linha)
        zebra = WHITE if i % 2 else CARD
        estilizar_celula(tab.cell(i, 0), c["nome"], tam=tam, fundo=zebra)
        estilizar_celula(tab.cell(i, 1), pct(c["var_grupo"]), tam=tam,
                         cor=cor_var(c["var_grupo"]), negrito=True, fundo=zebra,
                         alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 2), pct(c["var_mercado"]), tam=tam,
                         cor=cor_var(c["var_mercado"]), fundo=zebra,
                         alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 3), brl_sinal(c["oportunidade"]), tam=tam,
                         negrito=True, fundo=zebra, alinha=PP_ALIGN.RIGHT)


def preencher_prioridade(slide, dados):
    c = dados["categorias"][0]
    definir_titulo(slide, c["nome"])

    larg_p = CONT_LARG * 0.30
    retangulo(slide, CONT_X0, CONT_Y0, larg_p, CONT_ALT, AZUL_MARCA, raio=0.05)
    texto(slide, CONT_X0 + 0.3, CONT_Y0 + 0.3, larg_p - 0.6, 0.3,
          "OPORTUNIDADE PRIORITÁRIA", tam=10.5, cor=DOURADO_MARCA, negrito=True)
    texto(slide, CONT_X0 + 0.3, CONT_Y0 + 0.7, larg_p - 0.6, 0.7,
          brl_sinal(c["oportunidade"]), tam=24, cor=WHITE, negrito=True, fonte=FONT_H)
    share = c["oportunidade"] / dados["oportunidade_total"] * 100
    texto(slide, CONT_X0 + 0.3, CONT_Y0 + 1.4, larg_p - 0.6, 0.5,
          f"{share:.0f}% de toda a oportunidade mapeada", tam=10.5,
          cor=RGBColor(0xD8, 0xE9, 0xF6), espaco=1.2)
    for i, (rot, val) in enumerate([(dados["grupo"], c["var_grupo"]),
                                    ("Mercado", c["var_mercado"])]):
        y = CONT_Y0 + 2.3 + i * 0.9
        texto(slide, CONT_X0 + 0.3, y, larg_p - 0.6, 0.3, rot, tam=10.5,
              cor=RGBColor(0xD8, 0xE9, 0xF6))
        texto(slide, CONT_X0 + 0.3, y + 0.28, larg_p - 0.6, 0.45, pct(val),
              tam=20, cor=WHITE, negrito=True, fonte=FONT_H)

    x2 = CONT_X0 + larg_p + 0.4
    larg2 = CONT_X1 - x2
    larg3 = (larg2 - 0.3) / 2
    marcas = c.get("marcas") or {"negativas": [], "positivas": []}
    _preencher_coluna_marcas(slide, x2, larg3, "MARCAS EM QUEDA (TOP 3)",
                             marcas["negativas"], VERMELHO_MARCA)
    _preencher_coluna_marcas(slide, x2 + larg3 + 0.3, larg3, "MARCAS EM DESTAQUE (TOP 3)",
                             marcas["positivas"], VERDE)


def _linha_variacao_grupo(m):
    """Texto da variação do grupo pra um item de marca: casos especiais
    quando o número puro (%) engana - saída total de sortimento (tinha
    venda ano passado, zerou este ano) e ausência de base de comparação
    (não tinha venda ano passado, é item novo)."""
    venda = m.get("venda")
    venda_ano_ant = m.get("venda_ano_ant")
    if venda is None or venda_ano_ant is None:
        return f"Rede {pct(m['grupo'])}"
    if venda_ano_ant > 0 and venda == 0:
        return "Rede: saiu do sortimento"
    if venda_ano_ant == 0 and venda > 0:
        return "Rede: sem base comparativa"
    return f"Rede {pct(m['grupo'])}"


def _preencher_coluna_marcas(slide, x, larg, titulo, marcas, cor_titulo):
    """Mini-lista de marcas (até 3) usada nas duas colunas do slide de
    Categoria Prioritária - queda de um lado, destaque do outro."""
    texto(slide, x, CONT_Y0, larg, 0.3, titulo, tam=11, cor=cor_titulo, negrito=True)
    if not marcas:
        texto(slide, x, CONT_Y0 + 0.4, larg, 0.4, "Nenhuma marca nesta categoria.",
              tam=10, cor=MUTED, italico=True)
        return
    y = CONT_Y0 + 0.45
    alt_card = min(1.55, (CONT_ALT - 0.45) / len(marcas) - 0.12)
    for m in marcas:
        venda = m.get("venda")
        venda_ano_ant = m.get("venda_ano_ant")
        saiu_sortimento = venda_ano_ant is not None and venda_ano_ant > 0 and venda == 0
        retangulo(slide, x, y, larg, alt_card, CARD, raio=0.07, borda=BORDER)
        texto(slide, x + 0.22, y + 0.12, larg - 0.44, 0.3, m["nome"], tam=12.5,
              cor=TEXT, negrito=True, fonte=FONT_H)
        texto(slide, x + 0.22, y + 0.46, larg - 0.44, 0.26,
              f"{_linha_variacao_grupo(m)}   ·   Mercado {pct(m['mercado'])}",
              tam=9.5, cor=MUTED)
        if saiu_sortimento:
            texto(slide, x + 0.22, y + alt_card - 0.36, larg - 0.44, 0.3,
                  "Produto removido do sortimento", tam=11, cor=MUTED,
                  negrito=True, italico=True, fonte=FONT_H)
        else:
            texto(slide, x + 0.22, y + alt_card - 0.36, larg - 0.44, 0.3,
                  brl_sinal(m["oportunidade"]), tam=13, cor=cor_var(m["oportunidade"]),
                  negrito=True, fonte=FONT_H)
        y += alt_card + 0.12


def preencher_marcas_secao(slide, titulo_base, marcas, cor_serie):
    marcas = marcas[:MAX_LINHAS_RANKING]
    definir_titulo(slide, f"Marcas — {titulo_base}")

    if not marcas:
        # Categorias sem marca própria (hortifrúti, por exemplo) podem
        # deixar um comprador sem nenhuma marca no ranking - sem isso, o
        # gráfico abaixo quebra tentando desenhar zero categorias.
        texto(slide, CONT_X0, CONT_Y0, CONT_LARG, 0.4,
              "Nenhuma marca nesta seção.", tam=12, cor=MUTED, italico=True)
        return

    # Reserva espaço pra nota de rodapé ANTES de calcular a altura da linha
    # - senão, com a tabela cheia (12 marcas), a nota fica sem espaço e
    # simplesmente some, bem no caso em que ela é mais necessária.
    tem_descontinuada = any(m.get("descontinuada") for m in marcas)
    reserva_nota = 0.35 if tem_descontinuada else 0

    larg_tab = CONT_LARG * 0.5
    linhas = len(marcas) + 1
    alt_linha = min(0.42, (CONT_ALT - 0.1 - reserva_nota) / linhas)
    tab = slide.shapes.add_table(linhas, 4, Inches(CONT_X0), Inches(CONT_Y0),
                                 Inches(larg_tab), Inches(alt_linha * linhas)).table
    for col, fr in zip(tab.columns, (0.42, 0.19, 0.19, 0.20)):
        col.width = Inches(larg_tab * fr)
    for j, h in enumerate(["Marca", "Grupo", "Mercado", "Oportunidade"]):
        estilizar_celula(tab.cell(0, j), h, tam=10, cor=WHITE, negrito=True,
                         fundo=AZUL_MARCA,
                         alinha=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
    for i, m in enumerate(marcas, start=1):
        tab.rows[i].height = Inches(alt_linha)
        zebra = WHITE if i % 2 else CARD
        nome = m["nome"] + (" ⚠" if m.get("descontinuada") else "")
        estilizar_celula(tab.cell(i, 0), nome, tam=10, fundo=zebra, negrito=i <= 3)
        estilizar_celula(tab.cell(i, 1), pct(m["grupo"]), tam=10,
                         cor=cor_var(m["grupo"]), negrito=True, fundo=zebra,
                         alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 2), pct(m["mercado"]), tam=10,
                         cor=cor_var(m["mercado"]), fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 3), brl_sinal(m["oportunidade"]), tam=10,
                         negrito=True, fundo=zebra, alinha=PP_ALIGN.RIGHT)

    y_nota = CONT_Y0 + alt_linha * linhas + 0.12
    if tem_descontinuada and y_nota < CONT_Y1 - 0.3:
        texto(slide, CONT_X0, y_nota, larg_tab, 0.5,
              "⚠ Queda de 100% pode indicar saída de sortimento — o valor "
              "indicado é o potencial de recuperação caso o item volte ao mix.",
              tam=8.5, cor=MUTED, italico=True, espaco=1.1)

    x2 = CONT_X0 + larg_tab + 0.4
    ordenadas = list(reversed(marcas))
    cd = CategoryChartData()
    cd.categories = [m["nome"] for m in ordenadas]
    # o gráfico mostra magnitude (sempre positiva) - o sinal já fica
    # explícito na tabela ao lado, uma barra "negativa" inverteria o layout.
    cd.add_series("Oportunidade", tuple(abs(m["oportunidade"]) for m in ordenadas))
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x2),
                                Inches(CONT_Y0), Inches(CONT_X1 - x2),
                                Inches(CONT_ALT - 0.5), cd)
    estilizar_grafico(gf.chart, cor_serie, formato='"R$ "#,##0', tam_rotulo=9)


def preencher_acoes_sku(slide, dados):
    """
    Slide de plano de ação em nível de SKU pra categoria prioritária: SKUs
    com preço acima do mercado (qualquer marca da categoria) de um lado,
    candidatos a cadastro (vendem bem no mercado, ausentes na rede) do
    outro. Só é chamado quando existe categoria prioritária.
    """
    categoria = dados.get("categoria_prioritaria")
    definir_titulo(slide, f"{categoria} — Ações em SKU" if categoria else "Ações em SKU")

    larg = (CONT_LARG - 0.4) / 2
    _coluna_sku_preco_alto(slide, CONT_X0, larg, dados.get("sku_preco_alto", []))
    _coluna_sku_sortimento(slide, CONT_X0 + larg + 0.4, larg, dados.get("sku_sortimento", []))


def _card_sku(slide, x, y, larg, alt_card, nome, codigo_barras, marca, linhas_metrica, cor_metrica):
    """Card compacto de UM SKU: nome (com espaço garantido pra 2 linhas,
    nomes da Nielsen costumam ser longos), código de barras + marca
    (menor, muted), e 1-2 linhas de métrica ancoradas no rodapé do card."""
    retangulo(slide, x, y, larg, alt_card, CARD, raio=0.07, borda=BORDER)
    texto(slide, x + 0.22, y + 0.08, larg - 0.44, 0.36, nome, tam=10,
          cor=TEXT, negrito=True, fonte=FONT_H, espaco=1.0)
    texto(slide, x + 0.22, y + 0.46, larg - 0.44, 0.2,
          f"Cód. {codigo_barras}  ·  {marca}", tam=8, cor=MUTED)
    if isinstance(linhas_metrica, str):
        linhas_metrica = [linhas_metrica]
    alt_metrica = 0.22 * len(linhas_metrica)
    texto(slide, x + 0.22, y + alt_card - alt_metrica - 0.06, larg - 0.44, alt_metrica,
          linhas_metrica, tam=9.5, cor=cor_metrica, negrito=True, espaco=1.1)


def _coluna_sku_preco_alto(slide, x, larg, itens):
    texto(slide, x, CONT_Y0, larg, 0.3, "PREÇO ACIMA DO MERCADO", tam=11,
          cor=VERMELHO_MARCA, negrito=True)
    if not itens:
        texto(slide, x, CONT_Y0 + 0.4, larg, 0.5,
              "Nenhum item com preço 10%+ acima do mercado identificado "
              "nesta categoria.", tam=10, cor=MUTED, italico=True, espaco=1.15)
        return
    y = CONT_Y0 + 0.45
    alt_card = min(1.3, (CONT_ALT - 0.45) / len(itens) - 0.12)
    for item in itens:
        linhas = [
            f"Índice de Preço {item['price_index']:.0f}%  ·  Curva {item['curva_grupo']}  ·  "
            f"Distribuição {item['distribuicao']:.0f}%",
            f"PMV Rede {brl(item['pmv'])} · Mercado {brl(item['pmv_mercado'])}  ·  "
            f"Oferta Rede {item['venda_oferta']:.0f}% / Mercado {item['venda_oferta_mercado']:.0f}%",
        ]
        _card_sku(slide, x, y, larg, alt_card, item["nome"], item["codigo_barras"],
                  item["marca"], linhas, VERMELHO_MARCA)
        y += alt_card + 0.12


def _coluna_sku_sortimento(slide, x, larg, itens):
    texto(slide, x, CONT_Y0, larg, 0.3, "OPORTUNIDADE DE SORTIMENTO", tam=11,
          cor=AZUL_MARCA, negrito=True)
    if not itens:
        texto(slide, x, CONT_Y0 + 0.4, larg, 0.5,
              "Nenhum candidato a cadastro identificado nesta categoria.",
              tam=10, cor=MUTED, italico=True, espaco=1.15)
        return
    y = CONT_Y0 + 0.45
    alt_card = min(1.5, (CONT_ALT - 0.45) / len(itens) - 0.12)
    for item in itens:
        variacao = ("sem base comparativa" if item["variacao_mercado"] is None
                   else f"{pct(item['variacao_mercado'])} vs. ano anterior")
        linhas = [
            f"#{item['rank_mercado']} mais vendido no mercado  ·  Curva {item['curva_mercado']}",
            f"Venda Mercado {brl(item['venda_mercado'])}  ·  {variacao}",
            f"PMV Mercado {brl(item['pmv_mercado'])}  ·  Distribuição {item['distribuicao']:.0f}%",
        ]
        _card_sku(slide, x, y, larg, alt_card, item["nome"], item["codigo_barras"],
                  item["marca"], linhas, AZUL_MARCA)
        y += alt_card + 0.12


def preencher_competitividade(slide, itens_pagina, parte, total_partes):
    """
    Slide "Competitividade": itens Curva A pra nós E pro mercado (os mais
    relevantes, dos dois lados) com preço acima do mercado - candidatos
    naturais a ação de precificação, cobrindo TODAS as categorias do
    comprador nesse canal.
    """
    titulo = "Competitividade"
    if total_partes > 1:
        titulo += f" ({parte} de {total_partes})"
    definir_titulo(slide, titulo)

    if not itens_pagina:
        texto(slide, CONT_X0, CONT_Y0, CONT_LARG, 0.5,
              "Nenhum item Curva A (rede e mercado) com preço acima do "
              "mercado identificado neste canal.", tam=12, cor=MUTED, italico=True)
        return

    linhas = len(itens_pagina) + 1
    tam = 9

    tab = slide.shapes.add_table(linhas, 8, Inches(CONT_X0), Inches(CONT_Y0),
                                 Inches(CONT_LARG), Inches(ALT_LINHA_PRODUTO * linhas)).table
    for col, fr in zip(tab.columns, (0.26, 0.11, 0.11, 0.12, 0.11, 0.11, 0.09, 0.09)):
        col.width = Inches(CONT_LARG * fr)
    cabecalho = ["Item", "PMV Mercado", "PMV Rede", "Índice de Preço",
                "% Oferta Rede", "% Oferta Mercado", "Curva Rede", "Curva Mercado"]
    for j, h in enumerate(cabecalho):
        estilizar_celula(tab.cell(0, j), h, tam=9, cor=WHITE,
                         negrito=True, fundo=AZUL_MARCA,
                         alinha=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
    for i, item in enumerate(itens_pagina, start=1):
        tab.rows[i].height = Inches(ALT_LINHA_PRODUTO)
        zebra = WHITE if i % 2 else CARD
        estilizar_celula_produto(tab.cell(i, 0), item["nome"], item["codigo_barras"],
                                 tam=tam, fundo=zebra)
        estilizar_celula(tab.cell(i, 1), brl(item["pmv_mercado"]), tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 2), brl(item["pmv_grupo"]), tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 3), f"{item['price_index']:.0f}%", tam=tam,
                         cor=VERMELHO_MARCA, negrito=True, fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 4), f"{item['venda_oferta']:.0f}%", tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 5), f"{item['venda_oferta_mercado']:.0f}%", tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 6), str(item["curva_grupo"]), tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        estilizar_celula(tab.cell(i, 7), str(item["curva_mercado"]), tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)


def preencher_padrao_mercado(slide, dados):
    """
    Slide "Padrão de Mercado" - só pra categoria prioritária: como o
    mercado se comporta por faixa de preço (PMV), pra ajudar a enxergar
    onde vale mais a pena focar dentro da categoria (ex.: "a faixa de R$
    10 a R$ 15 concentra 40% da venda e cresce 12% vs. ano passado").
    """
    categoria = dados.get("categoria_prioritaria")
    definir_titulo(slide, f"{categoria} — Padrão de Mercado" if categoria else "Padrão de Mercado")

    faixas = dados.get("padrao_mercado") or []
    if not faixas:
        texto(slide, CONT_X0, CONT_Y0, CONT_LARG, 0.5,
              "Sem dados de mercado suficientes pra identificar um padrão de "
              "preço nesta categoria.", tam=12, cor=MUTED, italico=True)
        return

    texto(slide, CONT_X0, CONT_Y0, CONT_LARG, 0.4,
          "Como o mercado se distribui por faixa de preço médio (PMV) nesta categoria:",
          tam=12, cor=MUTED, italico=True)

    y0 = CONT_Y0 + 0.55
    linhas = len(faixas) + 1
    alt_linha = min(0.5, (CONT_Y1 - y0) / linhas)
    tam = 10.5 if alt_linha >= 0.42 else 9

    tab = slide.shapes.add_table(linhas, 5, Inches(CONT_X0), Inches(y0),
                                 Inches(CONT_LARG), Inches(alt_linha * linhas)).table
    for col, fr in zip(tab.columns, (0.24, 0.18, 0.18, 0.20, 0.20)):
        col.width = Inches(CONT_LARG * fr)
    cabecalho = ["Faixa de Preço", "% Venda Mercado", "Var. Mercado", "% Venda Rede", "Var. Rede"]
    for j, h in enumerate(cabecalho):
        estilizar_celula(tab.cell(0, j), h, tam=tam + 0.5, cor=WHITE, negrito=True,
                         fundo=AZUL_MARCA, alinha=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT)
    for i, f in enumerate(faixas, start=1):
        tab.rows[i].height = Inches(alt_linha)
        zebra = WHITE if i % 2 else CARD
        estilizar_celula(tab.cell(i, 0), f["faixa"], tam=tam, fundo=zebra, negrito=i == 1)
        estilizar_celula(tab.cell(i, 1), f"{f['participacao_mercado']:.0f}%", tam=tam,
                         fundo=zebra, alinha=PP_ALIGN.RIGHT)
        if f["variacao_mercado"] is None:
            estilizar_celula(tab.cell(i, 2), "sem base", tam=tam, cor=MUTED,
                             fundo=zebra, alinha=PP_ALIGN.RIGHT)
        else:
            estilizar_celula(tab.cell(i, 2), pct(f["variacao_mercado"]), tam=tam,
                             cor=cor_var(f["variacao_mercado"]), negrito=True, fundo=zebra,
                             alinha=PP_ALIGN.RIGHT)
        if f["participacao_grupo"] <= 0:
            estilizar_celula(tab.cell(i, 3), "sem venda", tam=tam, cor=MUTED,
                             fundo=zebra, alinha=PP_ALIGN.RIGHT)
        else:
            estilizar_celula(tab.cell(i, 3), f"{f['participacao_grupo']:.0f}%", tam=tam,
                             fundo=zebra, alinha=PP_ALIGN.RIGHT)
        if f["variacao_grupo"] is None:
            estilizar_celula(tab.cell(i, 4), "sem base" if f["participacao_grupo"] > 0 else "—",
                             tam=tam, cor=MUTED, fundo=zebra, alinha=PP_ALIGN.RIGHT)
        else:
            estilizar_celula(tab.cell(i, 4), pct(f["variacao_grupo"]), tam=tam,
                             cor=cor_var(f["variacao_grupo"]), negrito=True, fundo=zebra,
                             alinha=PP_ALIGN.RIGHT)

    faixa_top = faixas[0]
    y_nota = y0 + alt_linha * linhas + 0.25
    if y_nota < CONT_Y1 - 0.3:
        texto(slide, CONT_X0, y_nota, CONT_LARG, 0.4,
              f"A faixa {faixa_top['faixa']} concentra a maior fatia da venda do mercado "
              f"nesta categoria ({faixa_top['participacao_mercado']:.0f}%).",
              tam=10.5, cor=MUTED, italico=True)


# ============================================================================
# 5. MONTAGEM DOS DADOS (DataFrames do pipeline -> dict que os slides esperam)
# ============================================================================


def montar_dados_apresentacao(df_categoria_cpr, df_marca_cpr, marcas_por_categoria,
                              comprador, canal_label, dados_sku=None):
    """
    Monta o dict de dados de UM comprador/canal a partir dos DataFrames já
    prontos do pipeline.

    df_categoria_cpr: TODAS as categorias do comprador naquele canal (não só
    o Top 10 que vai pro e-mail) — é dividido aqui em "categorias"
    (Oportunidade Calculada < 0, o que precisa de atenção) e "positivos"
    (>= 0, onde a rede já acompanha ou supera o mercado).
    df_marca_cpr: TODAS as marcas do comprador naquele canal (mesma lógica
    da categoria) — dividido em Top 10 negativas ("marcas_oportunidades")
    e Top 10 positivas ("marcas_positivas").
    marcas_por_categoria: {categoria: {"negativas": [...], "positivas": [...]}},
    calculado uma vez por canal sobre TODAS as categorias
    (analise.resumo_marcas_por_categoria) e compartilhado entre todos os
    compradores daquele canal.

    Valores de "oportunidade" ficam sempre com o sinal original (negativo =
    queda/gap, positivo = destaque) - quem exibe decide o formato
    (brl_sinal só mostra o "-" quando negativo).
    """
    linha0 = df_categoria_cpr.iloc[0]

    def _categoria_dict(row):
        return {
            "nome": row["Categoria"],
            "var_grupo": row["Var.% Grupo"] * 100,
            "var_mercado": row["Var.% Mercado"] * 100,
            "oportunidade": row["Oportunidade Calculada"],
            "marcas": marcas_por_categoria.get(row["Categoria"], {"negativas": [], "positivas": []}),
        }

    negativas = (
        df_categoria_cpr[df_categoria_cpr["Oportunidade Calculada"] < 0]
        .sort_values("Oportunidade Calculada")  # maior gap (mais negativa) primeiro
    )
    positivas = (
        df_categoria_cpr[df_categoria_cpr["Oportunidade Calculada"] >= 0]
        .sort_values("Oportunidade Calculada", ascending=False)  # maior superávit primeiro
    )
    oportunidades = [_categoria_dict(row) for _, row in negativas.iterrows()]
    positivos = [_categoria_dict(row) for _, row in positivas.iterrows()]

    def _marca_dict(row):
        var_grupo = row["Var.% Grupo"] * 100
        return {
            "nome": row["Marca"],
            "grupo": var_grupo,
            "mercado": row["Var.% Mercado"] * 100,
            "oportunidade": row["Oportunidade Calculada"],
            # queda de ~100% na rede = provável saída de sortimento (o item
            # zerou de venda), não só uma "queda forte" comum.
            "descontinuada": row["Venda Ano Ant"] > 0 and row["Venda"] == 0,
        }

    # Uma marca pode ter linha em várias categorias (ex.: vendida em 3
    # categorias do mesmo comprador) - agrega por Marca ANTES de separar
    # em Oportunidades/Destaques Positivos, senão a mesma marca podia
    # aparecer nas duas tabelas ao mesmo tempo (queda numa categoria,
    # destaque em outra) com números que pareciam contraditórios.
    marcas_agregadas = analise.agregar_marcas_por_comprador(df_marca_cpr)
    marcas_neg = (
        marcas_agregadas[marcas_agregadas["Oportunidade Calculada"] < 0]
        .sort_values("Oportunidade Calculada")
        .head(MAX_LINHAS_RANKING)
    )
    marcas_pos = (
        marcas_agregadas[marcas_agregadas["Oportunidade Calculada"] >= 0]
        .sort_values("Oportunidade Calculada", ascending=False)
        .head(MAX_LINHAS_RANKING)
    )
    marcas_oportunidades = [_marca_dict(row) for _, row in marcas_neg.iterrows()]
    marcas_positivas = [_marca_dict(row) for _, row in marcas_pos.iterrows()]

    dados_sku = dados_sku or {}

    # "Oportunidade" só existe no parquet da Nielsen em nível de categoria -
    # não dá pra somar direto as categorias negativas pra ter um total de
    # comprador, porque isso ignora as categorias positivas (um comprador
    # pode estar MELHOR que o mercado no total mesmo tendo categorias
    # específicas com oportunidade). "oportunidade_cesta" é o gap real em
    # R$ no nível comprador: receita atual do grupo vs. a receita que teria
    # se tivesse acompanhado a variação do mercado no mesmo período -
    # equivalente ao totalizador "nível cesta" da ferramenta da Nielsen.
    # Pode ser positivo (grupo bateu o mercado no total) ou negativo.
    venda_total_grupo = linha0["Venda Total Grupo"]
    venda_ano_ant_total_grupo = linha0["Venda Ano Ant Total Grupo"]
    var_mercado_total_fracao = linha0["Var.% Mercado Total"]
    oportunidade_cesta = venda_total_grupo - venda_ano_ant_total_grupo * (1 + var_mercado_total_fracao)

    return {
        "cliente": comprador,
        "grupo": config.GRUPO_NOME_POR_CANAL.get(canal_label, canal_label),
        "periodo": f"Análise de Performance por Categoria — {canal_label}",
        "var_grupo_total": linha0["Var.% Grupo Total"] * 100,
        "var_mercado_total": linha0["Var.% Mercado Total"] * 100,
        "oportunidade_cesta": oportunidade_cesta,
        # soma das categorias com oportunidade negativa - NÃO é o total do
        # comprador (veja "oportunidade_cesta" acima); usado só pra medir
        # o peso relativo de cada categoria dentro do que está mapeado
        # como oportunidade (preencher_prioridade).
        "oportunidade_total": sum(c["oportunidade"] for c in oportunidades),
        "categorias": oportunidades,
        "positivos": positivos,
        "marcas_oportunidades": marcas_oportunidades,
        "marcas_positivas": marcas_positivas,
        "categoria_prioritaria": dados_sku.get("categoria_prioritaria"),
        "sku_preco_alto": dados_sku.get("preco_alto", []),
        "sku_sortimento": dados_sku.get("sortimento", []),
        "padrao_mercado": dados_sku.get("padrao_mercado", []),
        "competitividade": dados_sku.get("competitividade", []),
    }


def caminho_arquivo(comprador, canal_label):
    nome = f"{slug(comprador)}_{slug(canal_label)}.pptx"
    return config.PASTA_APRESENTACOES / nome


# ============================================================================
# 6. MONTAGEM FINAL
# ============================================================================


def gerar(dados, saida):
    n_conteudo = _contar_slides_necessarios(dados)
    _montar_esqueleto(config.CAMINHO_TEMPLATE_PPTX, n_conteudo, saida)

    prs = Presentation(saida)
    slides = list(prs.slides)

    preencher_capa(slides[0], dados)
    # slides[1] = slide 2 do template — não é tocado, de propósito

    idx = 2
    preencher_resumo(slides[idx], dados); idx += 1

    paginas_oportunidades = _paginar(dados["categorias"], MAX_LINHAS_TABELA_SECAO)
    for n, pagina in enumerate(paginas_oportunidades, start=1):
        preencher_tabela_secao(slides[idx], "Oportunidades", pagina, n, len(paginas_oportunidades))
        idx += 1

    if dados["categorias"]:
        preencher_prioridade(slides[idx], dados); idx += 1
        preencher_acoes_sku(slides[idx], dados); idx += 1
        if dados.get("padrao_mercado"):
            preencher_padrao_mercado(slides[idx], dados); idx += 1

    paginas_positivos = _paginar(dados["positivos"], MAX_LINHAS_TABELA_SECAO)
    for n, pagina in enumerate(paginas_positivos, start=1):
        preencher_tabela_secao(slides[idx], "Destaques Positivos", pagina, n, len(paginas_positivos))
        idx += 1

    preencher_marcas_secao(slides[idx], "Oportunidades", dados["marcas_oportunidades"], VERMELHO_MARCA); idx += 1
    preencher_marcas_secao(slides[idx], "Destaques Positivos", dados["marcas_positivas"], VERDE); idx += 1

    paginas_competitividade = _paginar(dados.get("competitividade", []), MAX_LINHAS_TABELA_PRODUTO)
    for n, pagina in enumerate(paginas_competitividade, start=1):
        preencher_competitividade(slides[idx], pagina, n, len(paginas_competitividade))
        idx += 1
    # slide seguinte (último) = "Obrigado" do template — não é tocado

    # O template original vem com o autor de quem criou o slide-base (fica
    # visível pra quem recebe o PPTX anexado no e-mail) - limpa antes de
    # salvar pra sair só com "Rede Top", não o nome de uma pessoa.
    prs.core_properties.author = "Rede Top"
    prs.core_properties.last_modified_by = "Rede Top"

    prs.save(saida)
    return len(list(prs.slides))


def gerar_para_comprador(df_categoria_cpr, df_marca_cpr, marcas_por_categoria,
                         comprador, canal_label, dados_sku=None):
    """Atalho: monta os dados e já gera o arquivo no caminho padrão
    (config.PASTA_APRESENTACOES), devolvendo o Path gerado."""
    dados = montar_dados_apresentacao(df_categoria_cpr, df_marca_cpr,
                                      marcas_por_categoria, comprador, canal_label, dados_sku)
    saida = caminho_arquivo(comprador, canal_label)
    gerar(dados, str(saida))
    return saida
