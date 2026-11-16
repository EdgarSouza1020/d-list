"""Pacote em Excel para a reunião quinzenal: as prioridades de D-LIST e o espaço para decidir.

Gera `reuniao_dlist_<data>.xlsx` com uma aba de resumo, uma aba por bandeira (só as sugestões
fortes que ainda não foram decididas) e um Leia-me. Depois da reunião, o arquivo preenchido é
lido por `app.import_decisions`.
"""

import re
from datetime import date
from itertools import count
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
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

BANDEIRAS = ("Rede Top", "Preceiro")
OPCOES_DECISAO = ("Aprovado", "Recusado", "Adiado")
MESES_NA_TABELA = 12  # ano móvel

COLUNAS_DECISAO = ["Decisão", "Motivo da decisão", "Responsável"]
COL_CODIGO = "Código"

_COR_CABECALHO = PatternFill("solid", fgColor="C0141F")
_COR_DECISAO = PatternFill("solid", fgColor="FFF4CC")
_ICONE = {OK: "✔", ALERTA: "⚠"}


def _eh_mes(coluna) -> bool:
    """Cabeçalhos de mês têm o formato 'mmm/aa' (ex.: 'jul/26')."""
    return re.fullmatch(r"[a-z]{3}/\d{2}", str(coluna)) is not None


def pending_priorities(result: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Sugestões fortes ainda sem decisão. As adiadas voltam para a mesa."""
    fortes = result[result["sugerido_dlist"] & (result["forca_sugestao"] == "forte")]
    ultima = decisions.rename(columns={"status": "decisao"})[
        ["bandeira", "cod_produto", "decisao"]
    ]
    fortes = fortes.merge(ultima, on=["bandeira", "cod_produto"], how="left")
    return fortes[fortes["decisao"].isna() | (fortes["decisao"] == "adiado")].reset_index(drop=True)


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


def build_rows(
    prioridades: pd.DataFrame, serie: pd.DataFrame, as_of: pd.Timestamp | None = None
) -> pd.DataFrame:
    """Tabela final de uma ou mais bandeiras, já com os nomes de coluna que vão para o Excel."""
    as_of = pd.Timestamp.today() if as_of is None else pd.Timestamp(as_of)
    df = prioridades.merge(_ultimos_meses(serie), on=["bandeira", "cod_produto"], how="left")
    meses = [c for c in df.columns if _eh_mes(c)]
    df = df.assign(
        **{
            COL_CODIGO: df["cod_produto"].astype(str),
            "Cód. barras": df["cod_barras"].astype(str),
            "Produto": df["produto"],
            "Departamento": df["departamento"],
            "Subgrupo": df["subgrupo"],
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
        COL_CODIGO, "Cód. barras", "Produto", "Departamento", "Subgrupo", "Perfil",
        "Venda média/mês", "Margem %", "Unid./mês", "Estoque parado (custo)", "Nosso preço",
        "Preço no mercado", "Categoria do mercado", "Faturamento no mercado", *meses,
        "Resumo", "História do produto", "Por que sugerimos",
    ]
    ordem_perfil = {PERFIL_NOVO: 0, PERFIL_VOLTOU: 1}
    df = df.assign(_perfil=df["Perfil"].map(ordem_perfil).fillna(2))
    df = df.sort_values(["_perfil", "Departamento", "Subgrupo", "Produto"])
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
    "Perfil": 14, "Categoria do mercado": 26, "Resumo": 46, "História do produto": 58,
    "Por que sugerimos": 80, "Decisão": 13, "Motivo da decisão": 34, "Responsável": 18,
}


def _escrever_bandeira(ws: Worksheet, dados: pd.DataFrame) -> None:
    colunas = [c for c in dados.columns if c != "bandeira"] + COLUNAS_DECISAO
    ws.append(colunas)
    for linha in dados.drop(columns="bandeira").itertuples(index=False):
        ws.append([None if pd.isna(v) else v for v in linha] + [None] * len(COLUNAS_DECISAO))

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
            if nome in COLUNAS_DECISAO:
                celula.fill = _COR_DECISAO

    ultima = ws.max_row
    posicao_decisao = colunas.index("Decisão") + 1
    letra_decisao = get_column_letter(posicao_decisao)
    validacao = DataValidation(
        type="list", formula1='"' + ",".join(OPCOES_DECISAO) + '"', allow_blank=True
    )
    validacao.error = "Escolha Aprovado, Recusado ou Adiado."
    ws.add_data_validation(validacao)
    validacao.add(f"{letra_decisao}2:{letra_decisao}{max(ultima, 2)}")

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


def _escrever_resumo(ws: Worksheet, listadas: pd.DataFrame) -> None:
    ws["A1"] = "Reunião de D-LIST: prioridades"
    ws["A1"].font = Font(bold=True, size=16)
    ws["A2"] = (
        f"Gerado em {date.today():%d/%m/%Y}. Só aparecem as sugestões fortes ainda sem decisão."
    )
    periodos = listadas["mercado_periodo"].dropna().unique()
    ws["A3"] = "Período da pesquisa de mercado: " + (" | ".join(periodos) or "sem dado")
    ws.append([])
    ws.append(["Bandeira", "Itens para decidir", "Venda mensal em jogo", "Estoque parado (custo)"])
    for coluna in ws[4]:
        coluna.fill = _COR_CABECALHO
        coluna.font = Font(bold=True, color="FFFFFF")
    for bandeira in BANDEIRAS:
        parte = listadas[listadas["bandeira"] == bandeira]
        ws.append(
            [bandeira, len(parte), parte["venda_media_mes"].sum(), parte["valor_estoque"].sum()]
        )
    for linha in ws["C5":f"D{ws.max_row}"]:
        for celula in linha:
            celula.number_format = '"R$" #,##0'

    ws.append([])
    inicio = ws.max_row + 1
    ws.append(["Departamento", *BANDEIRAS])
    for coluna in ws[inicio]:
        coluna.fill = _COR_CABECALHO
        coluna.font = Font(bold=True, color="FFFFFF")
    contagem = listadas.groupby(["departamento", "bandeira"]).size().unstack(fill_value=0)
    contagem = contagem.reindex(columns=list(BANDEIRAS), fill_value=0)
    for departamento, linha in contagem.iterrows():
        ws.append([departamento, *[int(v) for v in linha]])
    fim = ws.max_row

    if fim > inicio:
        grafico = BarChart()
        grafico.type = "bar"
        grafico.title = "Itens para decidir por departamento"
        grafico.add_data(Reference(ws, min_col=2, max_col=3, min_row=inicio, max_row=fim),
                         titles_from_data=True)
        grafico.set_categories(Reference(ws, min_col=1, min_row=inicio + 1, max_row=fim))
        grafico.height, grafico.width = 9, 18
        ws.add_chart(grafico, "F4")

    for letra, largura in zip("ABCD", (26, 20, 24, 24)):
        ws.column_dimensions[letra].width = largura


def _escrever_leia_me(ws: Worksheet) -> None:
    linhas = [
        ("Como usar", True),
        ("1. Abra a aba da sua bandeira (Rede Top ou Preceiro). Cada linha é um item que "
         "sugerimos tirar do sortimento.", False),
        ("2. Leia as colunas \"Resumo\" e \"Por que sugerimos\": elas explicam, com números, "
         "por que o item está na lista.", False),
        ("3. Nas colunas amarelas, escolha a Decisão (Aprovado, Recusado ou Adiado), escreva "
         "o Motivo e o seu nome em Responsável.", False),
        ("4. Recusar exige motivo. Itens recusados não voltam a ser sugeridos; os adiados "
         "voltam na próxima rodada.", False),
        ("5. Salve o arquivo e entregue para quem vai registrar as decisões.", False),
        ("", False),
        ("O que significam os termos", True),
        ("Sugestão forte: o item vende pouco e tem margem baixa comparado aos outros do "
         "mesmo subgrupo E o mercado também vende pouco dele.", False),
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


def write_workbook(listadas: pd.DataFrame, serie: pd.DataFrame, caminho: Path) -> Path:
    """Escreve o Excel da reunião e devolve o caminho."""
    tabela = build_rows(listadas, serie)
    livro = Workbook()
    _escrever_resumo(livro.active, listadas)
    livro.active.title = "Resumo"
    for bandeira in BANDEIRAS:
        dados = tabela[tabela["bandeira"] == bandeira]
        if not dados.empty:
            _escrever_bandeira(livro.create_sheet(bandeira), dados)
    _escrever_leia_me(livro.create_sheet("Leia-me"))
    caminho.parent.mkdir(parents=True, exist_ok=True)
    livro.save(caminho)
    return caminho


def free_path(caminho: Path) -> Path:
    """Caminho que dá para gravar: se o arquivo estiver aberto no Excel, usa o sufixo _2, _3..."""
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
    destino = free_path(config.OUTPUT_DIR / f"reuniao_dlist_{date.today():%Y-%m-%d}.xlsx")
    caminho = write_workbook(listadas, serie, destino)
    print(f"{len(listadas)} itens para decidir. Arquivo: {caminho}")
    print(f"Estoque parado nas prioridades: {brl(listadas['valor_estoque'].sum())}")


if __name__ == "__main__":
    main()
