"""Pacotes em Excel para a reunião quinzenal: as prioridades de D-LIST e o espaço para decidir.

Cada arquivo tem uma aba de resumo, uma aba por bandeira (só as sugestões da lista principal
que ainda não foram decididas) e um Leia-me. São gerados três tipos, um por papel:
- diretor: visão geral de tudo, sem campos para preencher;
- comprador: só os itens dele, com os campos do PARECER (de acordo ou discordo);
- gerente: só os itens dele, com os pareceres dos compradores já compilados ao lado de cada
  item e os campos da DECISÃO (é quem decide).
Todo arquivo abre com um painel de indicadores. Os arquivos preenchidos são lidos por
`app.import_decisions` (gerente) e `app.import_pareceres` (comprador).
"""

import re
import unicodedata
from datetime import date
from itertools import count
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from app import config
from app.decisions import load_decisions
from app.evidence import (
    ALERTA,
    OK,
    PERFIL_NOVO,
    PERFIL_VOLTOU,
    brl,
    build_evidence,
    build_history,
    build_resume_block,
    build_summary,
    mes_ano,
    product_profile,
)
from app.classify import LISTA_PRINCIPAL
from app.kpis import scope_kpis
from app.sales import SEM_INFORMACAO

PAPEL_DIRETOR, PAPEL_GERENTE, PAPEL_COMPRADOR = "diretor", "gerente", "comprador"
BANDEIRAS = ("Rede Top", "Preceiro")
OPCOES_DECISAO = ("Aprovado", "Recusado", "Adiado")
MESES_NA_TABELA = 12  # ano móvel

OPCOES_PARECER = ("De acordo", "Discordo")
MODO_DECISAO, MODO_PARECER, MODO_LEITURA = "decisao", "parecer", "leitura"
MODO_DO_PAPEL = {
    PAPEL_GERENTE: MODO_DECISAO, PAPEL_COMPRADOR: MODO_PARECER, PAPEL_DIRETOR: MODO_LEITURA,
}

COLUNAS_DECISAO = ["Decisão", "Motivo da decisão", "Responsável"]
COLUNAS_PARECER = ["Parecer do comprador", "Motivo do parecer"]
SEM_PARECER = "Sem parecer"
COL_CODIGO = "Código"

_COR_CABECALHO = PatternFill("solid", fgColor="C0141F")
_COR_DECISAO = PatternFill("solid", fgColor="FFF4CC")
_ICONE = {OK: "✔", ALERTA: "⚠"}


def _eh_mes(coluna) -> bool:
    """Cabeçalhos de mês têm o formato 'mmm/aa' (ex.: 'jul/26')."""
    return re.fullmatch(r"[a-z]{3}/\d{2}", str(coluna)) is not None


def pending_priorities(
    result: pd.DataFrame, decisions: pd.DataFrame, hoje: pd.Timestamp | None = None,
    meses_recusa: int = config.RECUSA_MESES,
) -> pd.DataFrame:
    """Sugestões da lista principal que precisam de decisão.

    Ficam de fora: as aprovadas e as recusadas há menos de `meses_recusa` meses (passado esse
    tempo, o item volta a ser sugerido). As adiadas voltam para a mesa.
    """
    hoje = pd.Timestamp.today() if hoje is None else pd.Timestamp(hoje)
    fortes = result[result["sugerido_dlist"] & (result["lista"] == LISTA_PRINCIPAL)]
    colunas = ["bandeira", "cod_produto", "status"] + (
        ["decidido_em"] if "decidido_em" in decisions.columns else []
    )
    ultima = decisions[colunas].rename(columns={"status": "decisao"})
    fortes = fortes.merge(ultima, on=["bandeira", "cod_produto"], how="left")

    if "decidido_em" in fortes.columns:
        limite = hoje - pd.DateOffset(months=meses_recusa)
        recusa_vencida = pd.to_datetime(fortes["decidido_em"]) <= limite
    else:  # sem data não dá para saber há quanto tempo foi recusado: considera recente
        recusa_vencida = pd.Series(False, index=fortes.index)
    volta = (
        fortes["decisao"].isna()
        | (fortes["decisao"] == "adiado")
        | ((fortes["decisao"] == "recusado") & recusa_vencida)
    )
    return fortes[volta].reset_index(drop=True)


def _ultimos_meses(serie: pd.DataFrame) -> pd.DataFrame:
    """Venda dos últimos meses fechados, uma coluna por mês."""
    meses = sorted(serie["mes_ref"].unique())[-MESES_NA_TABELA:]
    tabela = serie[serie["mes_ref"].isin(meses)].pivot_table(
        index=["bandeira", "cod_produto"], columns="mes_ref", values="venda", aggfunc="sum"
    )
    tabela = tabela.reindex(columns=meses).fillna(0)
    tabela.columns = [mes_ano(pd.Timestamp(m)) for m in tabela.columns]
    return tabela.reset_index()


def _justificativa(sku: pd.Series) -> str:
    verificacoes = "\n".join(
        f"{_ICONE.get(status, '•')} {texto}" for status, texto in build_evidence(sku)
    )
    return f"{build_summary(sku)}\n\n{verificacoes}"


def _com_pareceres(df: pd.DataFrame, pareceres: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta o parecer do comprador e o motivo; sem parecer vira 'Sem parecer'."""
    # nomes próprios: a classificação já tem uma coluna `motivo` que não pode colidir
    p = pareceres[["bandeira", "cod_produto", "parecer", "motivo"]].rename(
        columns={"parecer": "_parecer", "motivo": "_motivo_parecer"}
    )
    df = df.merge(p, on=["bandeira", "cod_produto"], how="left")
    rotulo = {"de acordo": "De acordo", "discordo": "Discordo"}
    return df.assign(**{
        COLUNAS_PARECER[0]: df["_parecer"].map(rotulo).fillna(SEM_PARECER),
        COLUNAS_PARECER[1]: df["_motivo_parecer"].fillna(""),
    })


def build_rows(
    prioridades: pd.DataFrame, serie: pd.DataFrame, as_of: pd.Timestamp | None = None,
    pareceres: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Tabela final de uma ou mais bandeiras, já com os nomes de coluna que vão para o Excel.
    Com `pareceres`, traz também o parecer do comprador (os que discordam vêm primeiro)."""
    as_of = pd.Timestamp.today() if as_of is None else pd.Timestamp(as_of)
    df = prioridades.merge(_ultimos_meses(serie), on=["bandeira", "cod_produto"], how="left")
    if pareceres is not None:
        df = _com_pareceres(df, pareceres)
    meses = [c for c in df.columns if _eh_mes(c)]
    df = df.assign(
        **{
            COL_CODIGO: df["cod_produto"].astype(str),
            "Cód. barras": df["cod_barras"].astype(str),
            "Produto": df["produto"],
            "Departamento": df["departamento"],
            "Subgrupo": df["subgrupo"],
            "Gerente": df["gerente"] if "gerente" in df else SEM_INFORMACAO,
            "Comprador": df["comprador"] if "comprador" in df else SEM_INFORMACAO,
            "Perfil": df.apply(product_profile, axis=1, as_of=as_of),
            "Venda média/mês": df["venda_media_mes"],
            "Margem %": df["margem_pct"],
            "Unid./mês": df["qtde_media_mes"],
            "Estoque parado (custo)": df["valor_estoque"],
            "Nosso preço": df["pmv"],
            "Preço no mercado": df["mercado_preco_medio"],
            "Categoria do mercado": df["mercado_categoria"],
            "Faturamento no mercado": df["mercado_valor"],
            "Resumo": df.apply(build_resume_block, axis=1),
            "História do produto": df.apply(
                lambda sku: "\n".join(build_history(sku, as_of)), axis=1
            ),
            "Por que sugerimos": df.apply(_justificativa, axis=1),
        }
    )
    colunas = [
        COL_CODIGO, "Cód. barras", "Produto", "Departamento", "Subgrupo", "Gerente", "Comprador",
        *(COLUNAS_PARECER if pareceres is not None else []),
        "Perfil", "Venda média/mês", "Margem %", "Unid./mês", "Estoque parado (custo)",
        "Nosso preço", "Preço no mercado", "Categoria do mercado", "Faturamento no mercado", *meses,
        "Resumo", "História do produto", "Por que sugerimos",
    ]
    ordem_perfil = {PERFIL_NOVO: 0, PERFIL_VOLTOU: 1}
    discordam = (
        (df[COLUNAS_PARECER[0]] != "Discordo").astype(int) if pareceres is not None else 0
    )
    df = df.assign(_perfil=df["Perfil"].map(ordem_perfil).fillna(2), _discorda=discordam)
    df = df.sort_values(["_discorda", "_perfil", "Departamento", "Subgrupo", "Produto"])
    return df[colunas + ["bandeira"]]


_FORMATOS = {
    "Venda média/mês": '"R$" #,##0',
    "Margem %": "0.0%",
    "Unid./mês": "#,##0",
    "Estoque parado (custo)": '"R$" #,##0',
    "Nosso preço": '"R$" #,##0.00',
    "Preço no mercado": '"R$" #,##0.00',
    "Faturamento no mercado": '"R$" #,##0',
}
_LARGURAS = {
    COL_CODIGO: 11, "Cód. barras": 15, "Produto": 38, "Departamento": 16, "Subgrupo": 22,
    "Gerente": 16, "Comprador": 20, "Perfil": 14, "Categoria do mercado": 26, "Resumo": 46,
    "História do produto": 58, "Por que sugerimos": 80, "Decisão": 13, "Motivo da decisão": 34,
    "Responsável": 18, "Parecer do comprador": 17, "Motivo do parecer": 34,
}


def _dropdown(ws: Worksheet, letra: str, ultima: int, opcoes: tuple, erro: str) -> None:
    validacao = DataValidation(type="list", formula1='"' + ",".join(opcoes) + '"', allow_blank=True)
    validacao.error = erro
    ws.add_data_validation(validacao)
    validacao.add(f"{letra}2:{letra}{max(ultima, 2)}")


def _escrever_bandeira(
    ws: Worksheet, dados: pd.DataFrame, modo: str = MODO_DECISAO, responsavel: str = ""
) -> None:
    """Escreve a aba de uma bandeira. Os campos amarelos dependem do modo: parecer (comprador),
    decisão (gerente, com o Responsável já preenchido) ou nenhum (diretor)."""
    extras = {MODO_DECISAO: COLUNAS_DECISAO, MODO_PARECER: COLUNAS_PARECER, MODO_LEITURA: []}[modo]
    colunas = [c for c in dados.columns if c != "bandeira"] + extras
    preenchido = {"Responsável": responsavel or None}
    ws.append(colunas)
    for linha in dados.drop(columns="bandeira").itertuples(index=False):
        ws.append(
            [None if pd.isna(v) else v for v in linha] + [preenchido.get(c) for c in extras]
        )

    for coluna in ws[1]:
        coluna.fill = _COR_CABECALHO
        coluna.font = Font(bold=True, color="FFFFFF")
        coluna.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[1].height = 34

    for indice, nome in enumerate(colunas, start=1):
        letra = get_column_letter(indice)
        ws.column_dimensions[letra].width = _LARGURAS.get(nome, 11)
        for celula in ws[letra][1:]:
            celula.alignment = Alignment(wrap_text=True, vertical="top")
            if nome in _FORMATOS:
                celula.number_format = _FORMATOS[nome]
            if nome in extras:
                celula.fill = _COR_DECISAO

    ultima = ws.max_row
    if modo == MODO_DECISAO:
        letra = get_column_letter(colunas.index("Decisão") + 1)
        _dropdown(ws, letra, ultima, OPCOES_DECISAO, "Escolha Aprovado, Recusado ou Adiado.")
    elif modo == MODO_PARECER:
        letra = get_column_letter(colunas.index(COLUNAS_PARECER[0]) + 1)
        _dropdown(ws, letra, ultima, OPCOES_PARECER, "Escolha De acordo ou Discordo.")
    if modo == MODO_DECISAO and COLUNAS_PARECER[0] in colunas and ultima >= 2:
        letra = get_column_letter(colunas.index(COLUNAS_PARECER[0]) + 1)
        for texto, cor, letra_cor in (("Discordo", "FFC7CE", "9C0006"),
                                      ("De acordo", "C6EFCE", "006100"),
                                      (SEM_PARECER, "EDEDED", "595959")):
            ws.conditional_formatting.add(
                f"{letra}2:{letra}{ultima}",
                CellIsRule(operator="equal", formula=[f'"{texto}"'],
                           fill=PatternFill("solid", bgColor=cor),
                           font=Font(bold=True, color=letra_cor)),
            )

    meses = [c for c in colunas if _eh_mes(c)]
    if meses and ultima >= 2:
        primeira, final = get_column_letter(colunas.index(meses[0]) + 1), get_column_letter(
            colunas.index(meses[-1]) + 1
        )
        for linha in range(2, ultima + 1):  # cada produto contra ele mesmo: mostra a tendência
            ws.conditional_formatting.add(
                f"{primeira}{linha}:{final}{linha}",
                ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max",
                               end_color="9CC3E6"),
            )
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions


_FUNDO_TILE = PatternFill("solid", fgColor="F2F2F2")
_BORDA_TILE = Border(*(Side(style="thin", color="BFBFBF"),) * 4)
_REAL = '"R$" #,##0'


def _tiles(k: dict) -> list[tuple[str, float, str]]:
    """Os indicadores do painel: (rótulo, valor, formato). Doze, em três linhas de quatro."""
    ultima_linha = (
        [("Pareceres: de acordo", k["pareceres_de_acordo"], "#,##0"),
         ("Pareceres: discordo", k["pareceres_discordo"], "#,##0"),
         ("Itens sem parecer", k["pareceres_pendentes"], "#,##0")]
        if "pareceres_de_acordo" in k
        else [("Itens novos no sortimento", k["skus_novos"], "#,##0"),
              ("Itens que voltaram ao mix", k["skus_voltaram"], "#,##0"),
              ("Itens antigos", k["skus_antigos"], "#,##0")]
    )
    return [
        ("SKUs avaliados", k["skus_avaliados"], "#,##0"),
        ("SKUs no quadrante D-List", k["skus_no_quadrante_dlist"], "#,##0"),
        ("SKUs prioritários para decidir", k["skus_para_decidir"], "#,##0"),
        ("% do portfólio avaliado na lista", k["pct_do_portfolio"], "0.00%"),
        ("Venda impactada (12 meses)", k["venda_impactada"], _REAL),
        ("% da venda do portfólio", k["pct_da_venda"], "0.00%"),
        ("Margem impactada (12 meses)", k["margem_impactada"], _REAL),
        ("Estoque parado (a custo)", k["estoque_parado"], _REAL),
        ("SKUs sem estoque (saem sem custo)", k["skus_sem_estoque"], "#,##0"),
        *ultima_linha,
    ]


def _escrever_tiles(ws: Worksheet, kpis: dict, linha_inicial: int) -> int:
    """Desenha os indicadores como cartões (rótulo em cima, número grande embaixo). Devolve a
    próxima linha livre."""
    for posicao, (rotulo, valor, formato) in enumerate(_tiles(kpis)):
        linha = linha_inicial + (posicao // 4) * 3
        coluna = posicao % 4 + 1
        topo, base = ws.cell(linha, coluna, rotulo), ws.cell(linha + 1, coluna, valor)
        topo.font, base.font = Font(size=9, color="595959"), Font(size=18, bold=True)
        base.number_format = formato
        for celula in (topo, base):
            celula.fill, celula.border = _FUNDO_TILE, _BORDA_TILE
            celula.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[linha].height = 28
        ws.row_dimensions[linha + 1].height = 30
    return linha_inicial + 3 * ((len(_tiles(kpis)) + 3) // 4)


def _cabecalho_tabela(ws: Worksheet, linha: int, titulos: list[str]) -> None:
    for coluna, titulo in enumerate(titulos, start=1):
        celula = ws.cell(linha, coluna, titulo)
        celula.fill, celula.font = _COR_CABECALHO, Font(bold=True, color="FFFFFF")


def _tabela_por(ws: Worksheet, linha: int, titulo: str, listadas: pd.DataFrame, coluna: str) -> int:
    """Itens, venda e estoque agrupados por `coluna` (gerente ou comprador). Devolve a próxima
    linha livre."""
    _cabecalho_tabela(ws, linha, [titulo, "Itens", "Venda impactada (12 meses)", "Estoque parado"])
    agrupado = listadas.groupby(coluna).agg(
        itens=("cod_produto", "size"), venda=("venda", "sum"), estoque=("valor_estoque", "sum"),
    ).sort_values("itens", ascending=False)
    for nome, dados in agrupado.iterrows():
        linha += 1
        ws.cell(linha, 1, nome)
        ws.cell(linha, 2, int(dados["itens"]))
        for coluna_valor, valor in ((3, dados["venda"]), (4, dados["estoque"])):
            ws.cell(linha, coluna_valor, valor).number_format = _REAL
    return linha + 2


def _escrever_resumo(
    ws: Worksheet, listadas: pd.DataFrame, kpis: dict, papel: str = PAPEL_GERENTE,
    para: str = "",
) -> None:
    """Primeira aba: indicadores em cartões, números por bandeira e por departamento (e, para o
    diretor, por gerente e por comprador)."""
    ws["A1"] = "Reunião de D-LIST: compilado" + (f" · {para}" if para else "")
    ws["A1"].font = Font(bold=True, size=16)
    ws["A2"] = (
        f"Gerado em {date.today():%d/%m/%Y}. As prioridades são as sugestões da lista principal "
        "ainda sem decisão; venda, margem e estoque são os dessas prioridades."
    )
    periodos = listadas["mercado_periodo"].dropna().unique() if len(listadas) else []
    ws["A3"] = "Período da pesquisa de mercado: " + (" | ".join(periodos) or "sem dado")
    ws.merge_cells("A2:D2")
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 32
    ws.page_setup.orientation = "landscape"  # na impressão, as 4 colunas ficam na mesma página
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    linha = _escrever_tiles(ws, kpis, 5) + 1

    _cabecalho_tabela(ws, linha, ["Bandeira", "Itens para decidir", "Venda impactada (12 meses)",
                                  "Estoque parado"])
    for bandeira in BANDEIRAS:
        parte = listadas[listadas["bandeira"] == bandeira]
        linha += 1
        ws.cell(linha, 1, bandeira)
        ws.cell(linha, 2, len(parte))
        ws.cell(linha, 3, float(parte["venda"].sum())).number_format = _REAL
        ws.cell(linha, 4, float(parte["valor_estoque"].sum())).number_format = _REAL
    linha += 2

    inicio = linha
    _cabecalho_tabela(ws, inicio, ["Departamento", *BANDEIRAS])
    contagem = listadas.groupby(["departamento", "bandeira"]).size().unstack(fill_value=0)
    contagem = contagem.reindex(columns=list(BANDEIRAS), fill_value=0)
    for departamento, dados in contagem.iterrows():
        linha += 1
        ws.cell(linha, 1, departamento)
        for coluna, valor in enumerate(dados, start=2):
            ws.cell(linha, coluna, int(valor))
    fim = linha
    if fim > inicio:
        grafico = BarChart()
        grafico.type = "bar"
        grafico.title = "Itens para decidir por departamento"
        grafico.add_data(Reference(ws, min_col=2, max_col=3, min_row=inicio, max_row=fim),
                         titles_from_data=True)
        grafico.set_categories(Reference(ws, min_col=1, min_row=inicio + 1, max_row=fim))
        grafico.height, grafico.width = 9, 18
        ws.add_chart(grafico, "F5")
    linha += 2

    if papel == PAPEL_DIRETOR:
        linha = _tabela_por(ws, linha, "Gerente", listadas, "gerente")
        _tabela_por(ws, linha, "Comprador", listadas, "comprador")

    for letra in "ABCD":
        ws.column_dimensions[letra].width = 28


_COMO_USAR = {
    PAPEL_GERENTE: [
        "1. A primeira aba traz os indicadores da sua carteira. Em seguida, abra a aba da "
        "bandeira (Rede Top ou Preceiro): cada linha é um item da sua carteira que sugerimos "
        "tirar do sortimento.",
        "2. Os compradores já deram o parecer deles: a coluna \"Parecer do comprador\" mostra "
        "De acordo, Discordo (com o motivo) ou Sem parecer. Os que discordam vêm primeiro.",
        "3. Leia as colunas \"Resumo\" e \"Por que sugerimos\": elas explicam, com números, "
        "por que o item está na lista. Os dossiês trazem as bases completas, se precisar "
        "conferir algum número.",
        "4. A decisão final é sua. Nas colunas amarelas, escolha a Decisão (Aprovado, Recusado "
        "ou Adiado), escreva o Motivo e confira o seu nome em Responsável.",
        "5. Recusar exige motivo. Itens recusados só voltam a ser sugeridos depois de 6 meses; "
        "os adiados voltam na próxima rodada.",
        "6. Salve o arquivo e devolva-o preenchido, corretamente e dentro do prazo. Um único "
        "arquivo contém todos os seus compradores.",
    ],
    PAPEL_COMPRADOR: [
        "1. A primeira aba traz os indicadores da sua carteira. Em seguida, abra a aba da "
        "bandeira: cada linha é um item da SUA carteira que está sugerido para sair do "
        "sortimento.",
        "2. Leia as colunas \"Resumo\" e \"Por que sugerimos\". Os dossiês trazem as bases "
        "completas, se precisar conferir algum número.",
        "3. Dê o seu parecer nas colunas amarelas: De acordo ou Discordo. Se discordar, o "
        "motivo é obrigatório (sazonalidade, exigência do fornecedor, lançamento...).",
        "4. Devolva o arquivo preenchido dentro do prazo. O seu parecer vai junto ao arquivo do "
        "gerente, que toma a decisão final.",
    ],
    PAPEL_DIRETOR: [
        "1. Visão geral de todas as sugestões da lista principal ainda sem decisão, das duas "
        "bandeiras. A primeira aba traz os indicadores e as tabelas por gerente e por comprador.",
        "2. Os compradores dão o parecer e os gerentes decidem, cada um no seu arquivo; este é só "
        "para acompanhar.",
    ],
}


def _escrever_leia_me(ws: Worksheet, papel: str = PAPEL_GERENTE) -> None:
    linhas = [
        ("Como usar", True),
        *[(texto, False) for texto in _COMO_USAR[papel]],
        ("", False),
        ("O que significam os termos", True),
        ("Lista principal: o item está entre os que menos vendem e menos dão margem do seu "
         "subgrupo (pior quartil nos dois) e o mercado não indica que ele vende bem.", False),
        ("Subgrupo: a família de produtos parecidos (ex.: cervejas lata). Cada item só é "
         "comparado com os da sua família e da sua bandeira.", False),
        ("Posição no mercado: lugar do item entre todos os da categoria na pesquisa de mercado "
         "(1 = o que mais vende).", False),
        ("Estoque parado (custo): unidades em estoque nas lojas vezes o custo unitário.", False),
        ("✔ confirma a sugestão  |  ⚠ pede atenção antes de aprovar  |  • apenas informação",
         False),
        ("Venda mês a mês: quanto o item vendeu (R$) em cada um dos últimos 12 meses fechados. "
         "Em cada linha, quanto mais azul, maior a venda daquele mês (mostra a tendência).",
         False),
        ("Perfil: Novo = entrou no sortimento há menos de 12 meses; Voltou ao mix = parou de "
         "vender por um longo período e retornou (conta como novo); Antigo = o resto.", False),
        ("Resumo: os números do item ao lado da média do subgrupo. A margem do subgrupo é a "
         "margem total dividida pela venda total.", False),
        ("História do produto: desde quando está no sortimento, quando começou a ser avaliado "
         "e em quantas lojas está ativo.", False),
    ]
    for texto, negrito in linhas:
        ws.append([texto])
        ws.cell(ws.max_row, 1).font = Font(bold=negrito, size=12 if negrito else 11)
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120


def write_workbook(
    listadas: pd.DataFrame, serie: pd.DataFrame, caminho: Path, papel: str = PAPEL_GERENTE,
    para: str = "", responsavel: str = "", as_of: pd.Timestamp | None = None,
    universo: pd.DataFrame | None = None, pareceres: pd.DataFrame | None = None,
) -> Path:
    """Escreve o Excel de um papel e devolve o caminho. `universo` é a carteira avaliada da
    pessoa (para os indicadores); `pareceres` (só para o gerente) traz o parecer dos compradores
    ao lado de cada item."""
    as_of = pd.Timestamp.today() if as_of is None else pd.Timestamp(as_of)
    modo = MODO_DO_PAPEL[papel]
    tabela = build_rows(listadas, serie, as_of, pareceres)
    kpis = scope_kpis(universo if universo is not None else listadas, listadas, as_of, pareceres)
    livro = Workbook()
    resumo = livro.active
    resumo.title = "Resumo"  # antes de criar o gráfico: ele guarda o nome da aba nas referências
    _escrever_resumo(resumo, listadas, kpis, papel, para)
    for bandeira in BANDEIRAS:
        dados = tabela[tabela["bandeira"] == bandeira]
        if not dados.empty:
            _escrever_bandeira(livro.create_sheet(bandeira), dados, modo, responsavel)
    _escrever_leia_me(livro.create_sheet("Leia-me"), papel)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    livro.save(caminho)
    return caminho


def _nome_de_arquivo(nome: str) -> str:
    """'Érica Duarte' -> 'Erica Duarte' (sem acento nem caracteres proibidos em nomes)."""
    ascii_ = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 .-]+", " ", ascii_)).strip() or "sem nome"


def write_packages(
    listadas: pd.DataFrame, serie: pd.DataFrame, pasta: Path,
    as_of: pd.Timestamp | None = None, dossies: dict[tuple[str, str], Path] | None = None,
    universo: pd.DataFrame | None = None, pareceres: pd.DataFrame | None = None,
    papeis: tuple[str, ...] = (PAPEL_DIRETOR, PAPEL_GERENTE, PAPEL_COMPRADOR),
) -> list[dict]:
    """Gera os arquivos dos `papeis` em `pasta` (Diretor/, Gerentes/, Compradores/) e devolve o
    manifesto: um dicionário por arquivo, com o papel, o nome, o caminho e os dossiês dos itens
    dessa pessoa (para o fluxo de envio anexar).

    `universo` é a classificação completa (base dos indicadores). `pareceres` só entra nos
    arquivos dos gerentes."""
    dossies = dossies or {}
    pacotes: list[dict] = []

    def gerar(papel: str, nome: str, parte: pd.DataFrame, subpasta: str, coluna: str) -> None:
        arquivo = free_path(pasta / subpasta / f"{_nome_de_arquivo(nome)}.xlsx")
        carteira = universo
        if universo is not None and coluna:
            carteira = universo[universo[coluna] == nome]
        write_workbook(
            parte, serie, arquivo, papel,
            para="" if papel == PAPEL_DIRETOR else nome,
            responsavel=nome if papel == PAPEL_GERENTE and nome != SEM_INFORMACAO else "",
            as_of=as_of, universo=carteira,
            pareceres=pareceres if papel == PAPEL_GERENTE else None,
        )
        anexos = sorted(
            str(dossies[chave])
            for chave in zip(parte["bandeira"], parte["cod_produto"])
            if chave in dossies and papel != PAPEL_DIRETOR
        )
        pacote = {
            "papel": papel, "nome": nome, "itens": len(parte), "arquivo": str(arquivo),
            "dossies": anexos, "sem_responsavel": nome == SEM_INFORMACAO,
        }
        if papel == PAPEL_COMPRADOR and "gerente" in parte.columns:
            pacote["gerentes"] = sorted(parte["gerente"].unique())
        pacotes.append(pacote)

    if PAPEL_DIRETOR in papeis:
        gerar(PAPEL_DIRETOR, "Visão geral", listadas, "Diretor", "")
    for papel, coluna, subpasta in ((PAPEL_GERENTE, "gerente", "Gerentes"),
                                    (PAPEL_COMPRADOR, "comprador", "Compradores")):
        if papel in papeis and coluna in listadas.columns:
            for nome, parte in listadas.groupby(coluna):
                gerar(papel, str(nome), parte, subpasta, coluna)
    return pacotes


def free_path(caminho: Path) -> Path:
    """Caminho que dá para gravar: se o arquivo estiver aberto no Excel, usa o sufixo _2, _3..."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    for tentativa in count(1):
        candidato = caminho if tentativa == 1 else caminho.with_stem(f"{caminho.stem}_{tentativa}")
        try:
            with candidato.open("ab"):
                return candidato
        except PermissionError:
            continue
    raise RuntimeError("inalcançável")


def main() -> None:
    resultado = pd.read_parquet(config.RESULT_PATH)
    serie = pd.read_parquet(config.SERIES_PATH)
    listadas = pending_priorities(resultado, load_decisions())
    pasta = config.OUTPUT_DIR / "reunioes" / f"{date.today():%Y-%m-%d}"
    pacotes = write_packages(listadas, serie, pasta, universo=resultado)
    print(f"{len(listadas)} itens para decidir. {len(pacotes)} arquivos em {pasta}")
    print(f"Estoque parado nas prioridades: {brl(listadas['valor_estoque'].sum())}")


if __name__ == "__main__":
    main()
