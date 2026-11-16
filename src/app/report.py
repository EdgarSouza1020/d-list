"""Pacotes em Excel para a reunião quinzenal: as prioridades de D-LIST e o espaço para decidir.

Cada arquivo tem uma aba de resumo, uma aba por bandeira (só as sugestões fortes que ainda não
foram decididas) e um Leia-me. São gerados três tipos, um por papel:
- diretor: visão geral de tudo, sem campos de decisão;
- gerente: só os itens da carteira dele, com os campos de decisão (é quem decide);
- comprador: só os itens dele, para ficar ciente (sem campos de decisão).
Depois da reunião, o arquivo do gerente preenchido é lido por `app.import_decisions`.
"""

import re
import unicodedata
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
from app.sales import SEM_INFORMACAO

PAPEL_DIRETOR, PAPEL_GERENTE, PAPEL_COMPRADOR = "diretor", "gerente", "comprador"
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


def pending_priorities(
    result: pd.DataFrame, decisions: pd.DataFrame, hoje: pd.Timestamp | None = None,
    meses_recusa: int = config.RECUSA_MESES,
) -> pd.DataFrame:
    """Sugestões fortes que precisam de decisão.

    Ficam de fora: as aprovadas e as recusadas há menos de `meses_recusa` meses (passado esse
    tempo, o item volta a ser sugerido). As adiadas voltam para a mesa.
    """
    hoje = pd.Timestamp.today() if hoje is None else pd.Timestamp(hoje)
    fortes = result[result["sugerido_dlist"] & (result["forca_sugestao"] == "forte")]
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
        "Perfil", "Venda média/mês", "Margem %", "Unid./mês", "Estoque parado (custo)",
        "Nosso preço", "Preço no mercado", "Categoria do mercado", "Faturamento no mercado", *meses,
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
    "Gerente": 16, "Comprador": 20, "Perfil": 14, "Categoria do mercado": 26, "Resumo": 46,
    "História do produto": 58, "Por que sugerimos": 80, "Decisão": 13, "Motivo da decisão": 34,
    "Responsável": 18,
}


def _escrever_bandeira(
    ws: Worksheet, dados: pd.DataFrame, com_decisao: bool = True, responsavel: str = ""
) -> None:
    """Escreve a aba de uma bandeira. Com `com_decisao`, acrescenta os campos amarelos (o
    Responsável já vem preenchido com o nome do gerente, que pode ser alterado)."""
    extras = COLUNAS_DECISAO if com_decisao else []
    colunas = [c for c in dados.columns if c != "bandeira"] + extras
    ws.append(colunas)
    for linha in dados.drop(columns="bandeira").itertuples(index=False):
        ws.append(
            [None if pd.isna(v) else v for v in linha]
            + [None, None, responsavel or None][: len(extras)]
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
            if nome in COLUNAS_DECISAO:
                celula.fill = _COR_DECISAO

    ultima = ws.max_row
    if com_decisao:
        letra_decisao = get_column_letter(colunas.index("Decisão") + 1)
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


def _tabela_por(ws: Worksheet, titulo: str, listadas: pd.DataFrame, coluna: str) -> None:
    """Itens, venda em jogo e estoque parado agrupados por `coluna` (gerente ou comprador)."""
    ws.append([])
    ws.append([titulo, "Itens", "Venda mensal em jogo", "Estoque parado (custo)"])
    for celula in ws[ws.max_row]:
        celula.fill = _COR_CABECALHO
        celula.font = Font(bold=True, color="FFFFFF")
    agrupado = listadas.groupby(coluna).agg(
        itens=("cod_produto", "size"), venda=("venda_media_mes", "sum"),
        estoque=("valor_estoque", "sum"),
    ).sort_values("itens", ascending=False)
    for nome, linha in agrupado.iterrows():
        ws.append([nome, int(linha["itens"]), linha["venda"], linha["estoque"]])
        for celula in ws[ws.max_row][2:4]:
            celula.number_format = '"R$" #,##0'


def _escrever_resumo(
    ws: Worksheet, listadas: pd.DataFrame, papel: str = PAPEL_GERENTE, para: str = ""
) -> None:
    ws["A1"] = "Reunião de D-LIST: prioridades" + (f" · {para}" if para else "")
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

    if papel == PAPEL_DIRETOR:
        _tabela_por(ws, "Gerente", listadas, "gerente")
        _tabela_por(ws, "Comprador", listadas, "comprador")

    for letra, largura in zip("ABCD", (26, 20, 24, 24)):
        ws.column_dimensions[letra].width = largura


_COMO_USAR = {
    PAPEL_GERENTE: [
        "1. Abra a aba da sua bandeira (Rede Top ou Preceiro). Cada linha é um item da sua "
        "carteira que sugerimos tirar do sortimento.",
        "2. Leia as colunas \"Resumo\" e \"Por que sugerimos\": elas explicam, com números, "
        "por que o item está na lista. Os dossiês trazem as bases completas, se precisar "
        "conferir algum número.",
        "3. Nas colunas amarelas, escolha a Decisão (Aprovado, Recusado ou Adiado), escreva "
        "o Motivo e confira o seu nome em Responsável.",
        "4. Recusar exige motivo. Itens recusados não voltam a ser sugeridos; os adiados "
        "voltam na próxima rodada.",
        "5. Salve o arquivo e devolva pelo canal combinado.",
    ],
    PAPEL_COMPRADOR: [
        "1. Este arquivo mostra os itens da SUA carteira que estão sugeridos para sair do "
        "sortimento. É para você ficar ciente: quem decide é o gerente.",
        "2. Leia as colunas \"Resumo\" e \"Por que sugerimos\". Se discordar de algum item "
        "(sazonalidade, exigência do fornecedor, lançamento), avise o seu gerente antes da "
        "decisão.",
        "3. Os dossiês trazem as bases completas, se precisar conferir algum número.",
    ],
    PAPEL_DIRETOR: [
        "1. Visão geral de todas as sugestões fortes ainda sem decisão, das duas bandeiras.",
        "2. O Resumo mostra quantos itens, venda em jogo e estoque parado por gerente e por "
        "comprador.",
        "3. As decisões são tomadas pelos gerentes nos arquivos deles; este arquivo é só "
        "para acompanhar.",
    ],
}


def _escrever_leia_me(ws: Worksheet, papel: str = PAPEL_GERENTE) -> None:
    linhas = [
        ("Como usar", True),
        *[(texto, False) for texto in _COMO_USAR[papel]],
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


def write_workbook(
    listadas: pd.DataFrame, serie: pd.DataFrame, caminho: Path, papel: str = PAPEL_GERENTE,
    para: str = "", responsavel: str = "", as_of: pd.Timestamp | None = None,
) -> Path:
    """Escreve o Excel da reunião para um papel e devolve o caminho. Só o gerente recebe os
    campos de decisão."""
    tabela = build_rows(listadas, serie, as_of)
    livro = Workbook()
    _escrever_resumo(livro.active, listadas, papel, para)
    livro.active.title = "Resumo"
    for bandeira in BANDEIRAS:
        dados = tabela[tabela["bandeira"] == bandeira]
        if not dados.empty:
            _escrever_bandeira(
                livro.create_sheet(bandeira), dados, papel == PAPEL_GERENTE, responsavel
            )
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
) -> list[dict]:
    """Gera os arquivos de cada papel em `pasta` (Diretor/, Gerentes/, Compradores/) e devolve
    o manifesto: um dicionário por arquivo, com o papel, o nome, o caminho e os dossiês dos
    itens dessa pessoa (para o fluxo de envio anexar)."""
    dossies = dossies or {}
    pacotes: list[dict] = []

    def gerar(papel: str, nome: str, parte: pd.DataFrame, subpasta: str) -> None:
        arquivo = free_path(pasta / subpasta / f"{_nome_de_arquivo(nome)}.xlsx")
        write_workbook(
            parte, serie, arquivo, papel,
            para="" if papel == PAPEL_DIRETOR else nome,
            responsavel=nome if papel == PAPEL_GERENTE and nome != SEM_INFORMACAO else "",
            as_of=as_of,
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

    gerar(PAPEL_DIRETOR, "Visão geral", listadas, "Diretor")
    for papel, coluna, subpasta in ((PAPEL_GERENTE, "gerente", "Gerentes"),
                                    (PAPEL_COMPRADOR, "comprador", "Compradores")):
        if coluna in listadas.columns:
            for nome, parte in listadas.groupby(coluna):
                gerar(papel, str(nome), parte, subpasta)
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
    pacotes = write_packages(listadas, serie, pasta)
    print(f"{len(listadas)} itens para decidir. {len(pacotes)} arquivos em {pasta}")
    print(f"Estoque parado nas prioridades: {brl(listadas['valor_estoque'].sum())}")


if __name__ == "__main__":
    main()
