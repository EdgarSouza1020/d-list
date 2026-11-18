"""PowerPoint mensal de acompanhamento do sortimento, no template oficial da empresa.

O arquivo é refeito a cada análise, com um bloco de 4 slides por mês (os meses antigos
continuam lá, vindos da foto mensal guardada em `historico_novos.parquet`):

    1. Itens novos: onde eles estão (maturação, avaliação, boa performance, D-LIST)
    2. Entradas e saídas do sortimento e o peso dos novos no faturamento
    3. O mesmo, por departamento
    4. O mesmo, por comprador e por gerente

Como o template é usado (mesma ideia do gerador de outro projeto): o slide 1 é a capa, o
slide 2 fica como está, o slide 3 é o molde de conteúdo (duplicado para cada slide) e o
último ("Obrigado") fica sempre no fim.
"""

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_TICK_MARK
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from app import config
from app.novos import ORDEM_SITUACOES, mes_saidas_confirmadas, quebra

AZUL = RGBColor(0x00, 0x82, 0xC8)
DOURADO = RGBColor(0xF9, 0xB0, 0x00)
VERMELHO = RGBColor(0xD5, 0x16, 0x1D)
VERDE = RGBColor(0x1E, 0x7A, 0x4C)
CARD = RGBColor(0xF3, 0xF7, 0xFB)
BORDA = RGBColor(0xDC, 0xE6, 0xF0)
TEXTO = RGBColor(0x20, 0x2A, 0x36)
SUAVE = RGBColor(0x62, 0x72, 0x84)
BRANCO = RGBColor(0xFF, 0xFF, 0xFF)
FONTE = "Calibri"

X0, X1, Y0, Y1 = 0.5, 12.8, 1.5, 7.1  # área útil dentro da moldura branca do slide 3
SLIDES_POR_MES = 4
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MAX_LINHAS = 11


def rotulo_mes(mes: pd.Timestamp) -> str:
    return f"{MESES[mes.month - 1]}/{mes.year}"


def inteiro(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def reais(valor: float) -> str:
    """R$ 1,2 mi / R$ 350 mil / R$ 800."""
    if abs(valor) >= 1e6:
        return f"R$ {valor / 1e6:,.1f} mi".replace(".", ",")
    if abs(valor) >= 1e3:
        return f"R$ {valor / 1e3:,.0f} mil".replace(",", ".")
    return f"R$ {valor:,.0f}"


def percentual(valor: float) -> str:
    return f"{valor * 100:.1f}%".replace(".", ",")


# --- esqueleto: duplica o slide 3 do template ---------------------------------------------

def _proximo(padrao: str, texto: str) -> int:
    numeros = [int(n) for n in re.findall(padrao, texto)]
    return max(numeros) + 1 if numeros else 1


def _ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def _rid_do_slide(pasta: Path, numero: int) -> str:
    rels = _ler(pasta / "ppt" / "_rels" / "presentation.xml.rels")
    achado = re.search(rf'Id="(rId\d+)"[^>]*Target="slides/slide{numero}\.xml"', rels)
    if not achado:
        raise RuntimeError(f"O template não tem o slide {numero}.")
    return achado.group(1)


def _duplicar_slide(pasta: Path, origem: int, depois_de: str) -> str:
    """Copia slide{origem}.xml, registra a cópia no pacote e a coloca depois do slide
    `depois_de`. Devolve o rId da cópia."""
    slides = pasta / "ppt" / "slides"
    novo = _proximo(r"slide(\d+)\.xml", " ".join(p.name for p in slides.glob("slide*.xml")))
    shutil.copyfile(slides / f"slide{origem}.xml", slides / f"slide{novo}.xml")
    rels_origem = slides / "_rels" / f"slide{origem}.xml.rels"
    if rels_origem.exists():
        shutil.copyfile(rels_origem, slides / "_rels" / f"slide{novo}.xml.rels")

    tipos = pasta / "[Content_Types].xml"
    tipos.write_text(
        _ler(tipos).replace(
            "</Types>",
            f'<Override PartName="/ppt/slides/slide{novo}.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>',
        ),
        encoding="utf-8",
    )
    rels_pres = pasta / "ppt" / "_rels" / "presentation.xml.rels"
    conteudo = _ler(rels_pres)
    rid = f"rId{_proximo(r'Id=.rId(\d+).', conteudo)}"
    rels_pres.write_text(
        conteudo.replace(
            "</Relationships>",
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/'
            f'2006/relationships/slide" Target="slides/slide{novo}.xml"/></Relationships>',
        ),
        encoding="utf-8",
    )
    pres = pasta / "ppt" / "presentation.xml"
    texto = _ler(pres)
    sld_id = _proximo(r'<p:sldId id="(\d+)"', texto) if "<p:sldId" in texto else 256
    marcador = f'r:id="{depois_de}"/>'
    posicao = texto.find(marcador)
    if posicao == -1:
        raise RuntimeError("Não achei o slide de referência no template.")
    posicao += len(marcador)
    pres.write_text(
        texto[:posicao] + f'<p:sldId id="{sld_id}" r:id="{rid}"/>' + texto[posicao:],
        encoding="utf-8",
    )
    return rid


def montar_esqueleto(template: Path, n_conteudo: int, saida: Path) -> None:
    """Copia o template e duplica o slide 3 até ter `n_conteudo` slides de conteúdo."""
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp) / "pacote"
        with zipfile.ZipFile(template) as zip_in:
            zip_in.extractall(pasta)
        depois_de = _rid_do_slide(pasta, 3)
        for _ in range(n_conteudo - 1):
            depois_de = _duplicar_slide(pasta, 3, depois_de)
        saida.unlink(missing_ok=True)
        with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as zip_out:
            for arquivo in pasta.rglob("*"):
                if arquivo.is_file():
                    zip_out.write(arquivo, arquivo.relative_to(pasta).as_posix())


# --- desenho ------------------------------------------------------------------------------

def _por_nome(slide, nome: str):
    for forma in slide.shapes:
        if forma.name == nome:
            return forma
    raise KeyError(f"Sem o shape {nome!r} no slide do template.")


def _definir_texto(forma, texto: str, tamanho: int | None = None) -> None:
    """Troca o texto mantendo a formatação do template."""
    paragrafo = forma.text_frame.paragraphs[0]
    if not paragrafo.runs:
        paragrafo.add_run()
    paragrafo.runs[0].text = texto
    for extra in paragrafo.runs[1:]:
        extra.text = ""
    if tamanho:
        paragrafo.runs[0].font.size = Pt(tamanho)


def _titulo(slide, texto: str) -> None:
    _definir_texto(_por_nome(slide, "CaixaDeTexto 3"), texto, 30 if len(texto) <= 30 else 22)


def _texto(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    slide, x, y, largura, altura, conteudo, tamanho=12, cor=TEXTO, negrito=False,
    alinha=PP_ALIGN.LEFT, ancora=MSO_ANCHOR.TOP,
) -> None:
    caixa = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(largura), Inches(altura))
    quadro = caixa.text_frame
    quadro.word_wrap = True
    quadro.margin_left = quadro.margin_right = quadro.margin_top = quadro.margin_bottom = 0
    quadro.vertical_anchor = ancora
    paragrafo = quadro.paragraphs[0]
    paragrafo.alignment = alinha
    run = paragrafo.add_run()
    run.text = conteudo
    run.font.size, run.font.bold, run.font.name = Pt(tamanho), negrito, FONTE
    run.font.color.rgb = cor


def _cartao(slide, x, y, largura, altura, valor: str, rotulo: str, cor=AZUL) -> None:
    forma = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(largura), Inches(altura)
    )
    forma.adjustments[0] = 0.08
    forma.fill.solid()
    forma.fill.fore_color.rgb = CARD
    forma.line.color.rgb = BORDA
    forma.shadow.inherit = False
    barra = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + 0.12), Inches(0.07), Inches(altura - 0.24)
    )
    barra.fill.solid()
    barra.fill.fore_color.rgb = cor
    barra.line.fill.background()
    barra.shadow.inherit = False
    _texto(slide, x + 0.22, y + 0.12, largura - 0.3, altura * 0.5, valor, 24, cor, True,
           ancora=MSO_ANCHOR.MIDDLE)
    _texto(slide, x + 0.22, y + altura * 0.58, largura - 0.3, altura * 0.38, rotulo, 11, SUAVE)


def _tabela(slide, x, y, largura, cabecalho: list[str], linhas: list[list[str]],
            larguras: list[float]) -> None:
    altura_linha = 0.34
    forma = slide.shapes.add_table(
        len(linhas) + 1, len(cabecalho), Inches(x), Inches(y), Inches(largura),
        Inches(altura_linha * (len(linhas) + 1)),
    )
    tabela = forma.table
    for coluna, proporcao in enumerate(larguras):
        tabela.columns[coluna].width = Inches(largura * proporcao)
    for i, linha in enumerate([cabecalho, *linhas]):
        tabela.rows[i].height = Inches(altura_linha)
        for j, valor in enumerate(linha):
            celula = tabela.cell(i, j)
            celula.margin_left = celula.margin_right = Inches(0.08)
            celula.margin_top = celula.margin_bottom = Inches(0.03)
            celula.vertical_anchor = MSO_ANCHOR.MIDDLE
            celula.fill.solid()
            celula.fill.fore_color.rgb = AZUL if i == 0 else (CARD if i % 2 == 0 else BRANCO)
            paragrafo = celula.text_frame.paragraphs[0]
            paragrafo.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
            run = paragrafo.add_run()
            run.text = valor
            run.font.size, run.font.name = Pt(10), FONTE
            run.font.bold = i == 0
            run.font.color.rgb = BRANCO if i == 0 else TEXTO


def _estilo_grafico(grafico, legenda: bool) -> None:
    grafico.has_title = False
    grafico.has_legend = legenda
    if legenda:
        grafico.legend.position = XL_LEGEND_POSITION.BOTTOM
        grafico.legend.include_in_layout = False
        grafico.legend.font.size = Pt(10)
    for eixo in (grafico.category_axis, grafico.value_axis):
        eixo.tick_labels.font.size = Pt(10)
        eixo.tick_labels.font.color.rgb = SUAVE
        eixo.major_tick_mark = XL_TICK_MARK.NONE
    grafico.value_axis.has_major_gridlines = False
    grafico.value_axis.visible = False
    grafico.plots[0].gap_width = 60
    grafico.plots[0].has_data_labels = True
    rotulos = grafico.plots[0].data_labels
    rotulos.font.size = Pt(10)
    rotulos.number_format, rotulos.number_format_is_linked = "#,##0", False


def _grafico(slide, x, y, largura, altura, categorias, series: dict[str, list[float]],
             cores: list[RGBColor], tipo=XL_CHART_TYPE.COLUMN_CLUSTERED) -> None:
    dados = CategoryChartData()
    dados.categories = categorias
    for nome, valores in series.items():
        dados.add_series(nome, valores)
    grafico = slide.shapes.add_chart(
        tipo, Inches(x), Inches(y), Inches(largura), Inches(altura), dados
    ).chart
    _estilo_grafico(grafico, legenda=len(series) > 1)
    for serie, cor in zip(grafico.series, cores):
        serie.format.fill.solid()
        serie.format.fill.fore_color.rgb = cor


# --- os 4 slides de cada mês --------------------------------------------------------------

def slide_novos(slide, foto: pd.Series, mes: pd.Timestamp) -> None:
    _titulo(slide, f"Itens novos · {rotulo_mes(mes)}")
    _texto(slide, X0, Y0, X1 - X0, 0.5,
           "Itens que começaram a vender nos últimos 6 meses (a data é a da primeira venda). "
           "A fase de maturação dura 90 dias.", 12, SUAVE)
    largura = (X1 - X0 - 0.2 * 3) / 4
    cartoes = [
        (inteiro(foto["sortimento"]), "SKUs no sortimento", AZUL),
        (inteiro(foto["novos_6m"]), "SKUs novos (últimos 6 meses)", AZUL),
        (inteiro(foto["alertas"]), "em alerta: ainda sem nota, mas já fracos", DOURADO),
        (inteiro(foto[ORDEM_SITUACOES[3]]), "sugestões de D-LIST entre os novos", VERMELHO),
    ]
    for i, (valor, rotulo, cor) in enumerate(cartoes):
        _cartao(slide, X0 + i * (largura + 0.2), Y0 + 0.65, largura, 1.2, valor, rotulo, cor)
    _texto(slide, X0, Y0 + 2.1, 6, 0.3, "Onde estão os SKUs novos", 14, TEXTO, True)
    _grafico(
        slide, X0, Y0 + 2.45, 7.2, 3.0, ORDEM_SITUACOES,
        {"SKUs": [float(foto[s]) for s in ORDEM_SITUACOES]}, [AZUL],
        tipo=XL_CHART_TYPE.BAR_CLUSTERED,
    )
    _texto(
        slide, 8.1, Y0 + 2.45, X1 - 8.1, 3.0,
        "Em maturação: menos de 90 dias de venda, não é julgado.\n\n"
        "Em avaliação: já passou dos 90 dias, mas tem poucos meses para julgar.\n\n"
        "Boa performance: já julgado e fora da D-LIST.\n\n"
        "Sugestão de D-LIST: já julgado e entre os piores do subgrupo.\n\n"
        "Alerta: ainda sem nota, mas no pior quartil do subgrupo desde a entrada. Não é "
        "sugestão de D-LIST.",
        11, SUAVE,
    )


def _cartoes_do_mes(slide, total: pd.Series, mes: pd.Timestamp) -> None:
    confirmado = mes_saidas_confirmadas(mes)
    largura = (X1 - X0 - 0.2 * 4) / 5
    cartoes = [
        (inteiro(total["entraram"]), f"SKUs entraram em {rotulo_mes(mes)}", VERDE),
        (inteiro(total["sairam"]), f"SKUs saíram em {rotulo_mes(confirmado)}", VERMELHO),
        (reais(total["venda_novos"]), "venda dos itens novos no mês", AZUL),
        (percentual(total["pct_venda_novos"]), "do faturamento vem dos novos", AZUL),
        (reais(total["venda_perdida"]), "venda mensal que os que saíram faziam", DOURADO),
    ]
    for i, (valor, rotulo, cor) in enumerate(cartoes):
        _cartao(slide, X0 + i * (largura + 0.2), Y0 + 0.65, largura, 1.2, valor, rotulo, cor)


def slide_entradas_saidas(slide, base: pd.DataFrame, mes: pd.Timestamp) -> None:
    _titulo(slide, f"Entradas e saídas · {rotulo_mes(mes)}")
    _texto(slide, X0, Y0, X1 - X0, 0.5,
           "O item é dado como saído depois de 3 meses fechados sem vender; por isso as "
           "saídas aparecem com 3 meses de atraso. A venda dos novos é bruta: não desconta "
           "o que o item tirou de outros.", 12, SUAVE)
    _cartoes_do_mes(slide, quebra(base, mes).iloc[0], mes)

    meses = sorted(base["mes"].unique())[-12:]
    por_mes = base.groupby("mes")[["entraram", "sairam"]].sum().reindex(meses)
    confirmado = mes_saidas_confirmadas(mes)
    por_mes.loc[por_mes.index > confirmado, "sairam"] = float("nan")
    _texto(slide, X0, Y0 + 2.1, 8, 0.3, "SKUs que entraram e que saíram (12 meses)", 14,
           TEXTO, True)
    _grafico(
        slide, X0, Y0 + 2.4, X1 - X0, 3.1, [rotulo_mes(pd.Timestamp(m)) for m in meses],
        {"Entraram": por_mes["entraram"].tolist(),
         "Saíram": [None if pd.isna(v) else v for v in por_mes["sairam"]]},
        [VERDE, VERMELHO],
    )


def _linhas_quebra(dados: pd.DataFrame) -> list[list[str]]:
    return [
        [str(linha.iloc[0])[:26], inteiro(linha["entraram"]), inteiro(linha["sairam"]),
         reais(linha["venda_novos"]),
         percentual(linha["pct_venda_novos"]) if pd.notna(linha["pct_venda_novos"]) else "-",
         reais(linha["venda_perdida"])]
        for _, linha in dados.head(MAX_LINHAS).iterrows()
    ]


def _cabecalho_quebra(nome: str, mes: pd.Timestamp) -> list[str]:
    return [nome, "Entraram", f"Saíram ({MESES[mes_saidas_confirmadas(mes).month - 1]})",
            "Venda novos", "% do fat.", "Venda perdida"]


def slide_departamento(slide, base: pd.DataFrame, mes: pd.Timestamp) -> None:
    _titulo(slide, f"Por departamento · {rotulo_mes(mes)}")
    dados = quebra(base, mes, "departamento")
    _tabela(slide, X0, Y0 + 0.2, X1 - X0, _cabecalho_quebra("Departamento", mes),
            _linhas_quebra(dados), [0.28, 0.1, 0.14, 0.18, 0.12, 0.18])
    _texto(slide, X0, Y1 - 0.3, X1 - X0, 0.3,
           "Ordenado pela venda do mês. Entradas e venda dos novos no mês de referência; "
           "saídas no último mês já confirmado.", 10, SUAVE)


def slide_responsaveis(slide, base: pd.DataFrame, mes: pd.Timestamp) -> None:
    _titulo(slide, f"Por comprador e gerente · {rotulo_mes(mes)}")
    metade = (X1 - X0 - 0.3) / 2
    for i, (coluna, nome) in enumerate([("comprador", "Comprador"), ("gerente", "Gerente")]):
        dados = quebra(base, mes, coluna).head(8)
        cabecalho = [nome, "Entr.", "Saíram", "Venda novos", "% fat."]
        linhas = [linha[:5] for linha in _linhas_quebra(dados)]
        _tabela(slide, X0 + i * (metade + 0.3), Y0 + 0.2, metade, cabecalho, linhas,
                [0.34, 0.12, 0.14, 0.24, 0.16])


def _capa(slide, mes: pd.Timestamp) -> None:
    _definir_texto(_por_nome(slide, "CaixaDeTexto 2"), "D-LIST", 54)
    _definir_texto(
        _por_nome(slide, "CaixaDeTexto 3"), f"Acompanhamento do sortimento · {rotulo_mes(mes)}"
    )


def gerar(
    template: Path | None = None, saida: Path | None = None,
    base: pd.DataFrame | None = None, historico: pd.DataFrame | None = None,
) -> Path:
    """Refaz o PowerPoint com um bloco de slides para cada mês da foto mensal."""
    template = template or config.TEMPLATE_PPTX
    saida = saida or config.PPTX_PATH
    base = pd.read_parquet(config.MONTHLY_PATH) if base is None else base
    historico = pd.read_parquet(config.NOVOS_HISTORY_PATH) if historico is None else historico
    historico = historico[historico["bandeira"] == "Total"].sort_values("mes")
    if historico.empty:
        raise ValueError("Ainda não há foto mensal para montar a apresentação.")

    montar_esqueleto(template, SLIDES_POR_MES * len(historico), saida)
    apresentacao = Presentation(saida)
    slides = list(apresentacao.slides)
    _capa(slides[0], historico["mes"].max())
    conteudo = slides[2:2 + SLIDES_POR_MES * len(historico)]
    for i, (_, foto) in enumerate(historico.iterrows()):
        mes = pd.Timestamp(foto["mes"])
        bloco = conteudo[i * SLIDES_POR_MES:(i + 1) * SLIDES_POR_MES]
        slide_novos(bloco[0], foto, mes)
        slide_entradas_saidas(bloco[1], base, mes)
        slide_departamento(bloco[2], base, mes)
        slide_responsaveis(bloco[3], base, mes)
    saida.parent.mkdir(parents=True, exist_ok=True)
    apresentacao.save(saida)
    return saida
