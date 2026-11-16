"""Acompanhamento diário do estoque dos itens aprovados para D-LIST.

Depois que um item é aprovado, cada loja precisa "baixar" o estoque dele (vender, transferir ou
dar baixa). Todo dia este módulo mostra, por loja e por item, o que ainda não foi baixado, e
envia o resumo para o comprador, o gerente e o diretor.
"""

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app import config
from app.report import (
    PAPEL_COMPRADOR,
    PAPEL_DIRETOR,
    PAPEL_GERENTE,
    _nome_de_arquivo,
    free_path,
)

_CABECALHO = PatternFill("solid", fgColor="C0141F")
_VERMELHO = PatternFill("solid", bgColor="FFC7CE")
_VERDE = PatternFill("solid", bgColor="C6EFCE")


def nome_da_loja(loja: str) -> str:
    """'007' -> '007 - Bela Vista'."""
    nome = config.NOMES_LOJAS.get(loja)
    return f"{loja} - {nome}" if nome else loja


def _estoque_dos_aprovados(stock: pd.DataFrame, approved: pd.DataFrame) -> pd.DataFrame:
    """Linhas de estoque (loja x item aprovado) com saldo positivo, já com o valor a custo."""
    s = stock.copy()
    s["bandeira"] = s["idunidade"].map(config.BANDEIRA_DA_LOJA)
    s["cod_produto"] = s["idproduto"].astype(str)
    s = s[s["bandeira"].notna() & (s["estoque"] > 0)]
    linhas = s.merge(approved[["bandeira", "cod_produto"]], on=["bandeira", "cod_produto"])
    linhas["valor"] = linhas["estoque"] * linhas["custo_estoque"]
    return linhas.rename(columns={"idunidade": "loja"})


def store_table(stock: pd.DataFrame, approved: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por loja: quantos itens aprovados ainda têm estoque nela e quanto vale."""
    com_estoque = _estoque_dos_aprovados(stock, approved)
    aprovados = approved.groupby("bandeira").size()
    lojas = pd.DataFrame(
        [(l, b) for b, ls in config.LOJAS_POR_BANDEIRA.items() for l in ls],
        columns=["loja", "bandeira"],
    )
    resumo = com_estoque.groupby("loja").agg(
        itens_com_estoque=("cod_produto", "nunique"), unidades=("estoque", "sum"),
        valor=("valor", "sum"),
    )
    lojas = lojas.merge(resumo, on="loja", how="left").fillna(
        {"itens_com_estoque": 0, "unidades": 0, "valor": 0}
    )
    lojas["itens_aprovados"] = lojas["bandeira"].map(aprovados).fillna(0).astype(int)
    lojas["itens_com_estoque"] = lojas["itens_com_estoque"].astype(int)
    lojas["status"] = lojas["itens_com_estoque"].map(lambda n: "Pendente" if n else "Baixou")
    lojas["nome"] = lojas["loja"].map(nome_da_loja)
    lojas = lojas[lojas["itens_aprovados"] > 0]
    return lojas.sort_values(["status", "valor"], ascending=[False, False]).reset_index(drop=True)


def item_table(stock: pd.DataFrame, approved: pd.DataFrame, hoje: pd.Timestamp) -> pd.DataFrame:
    """Uma linha por item aprovado: em quantas lojas ainda tem estoque e quais são."""
    com_estoque = _estoque_dos_aprovados(stock, approved)
    chave = ["bandeira", "cod_produto"]
    por_item = com_estoque.groupby(chave).agg(
        lojas_com_estoque=("loja", "nunique"), unidades=("estoque", "sum"), valor=("valor", "sum"),
        lojas=("loja", lambda l: ", ".join(nome_da_loja(x) for x in sorted(l))),
    )
    t = approved.merge(por_item, on=chave, how="left")
    t[["lojas_com_estoque", "unidades", "valor"]] = t[
        ["lojas_com_estoque", "unidades", "valor"]
    ].fillna(0)
    t["lojas"] = t["lojas"].fillna("")
    t["status"] = t["lojas_com_estoque"].map(lambda n: "Pendente" if n else "Zerado")
    t["dias_desde_aprovacao"] = (hoje - pd.to_datetime(t["decidido_em"]).dt.normalize()).dt.days
    return t.sort_values(["status", "valor"], ascending=[False, False]).reset_index(drop=True)


def stock_history(history_dir: Path, approved: pd.DataFrame) -> pd.DataFrame:
    """Evolução dia a dia do estoque dos aprovados, lida das fotos guardadas no histórico."""
    partes = []
    pares = approved[["bandeira", "cod_produto"]].drop_duplicates()
    for arquivo in sorted((history_dir / "estoque").glob("*.parquet")):
        foto = pd.read_parquet(
            arquivo, columns=["idproduto", "idunidade", "data", "estoque", "custo_estoque"]
        )
        com = _estoque_dos_aprovados(foto, pares)
        if com.empty:
            partes.append(pd.DataFrame({"data": [foto["data"].iloc[0]]}).assign(
                bandeira=None, cod_produto=None, unidades=0.0, valor=0.0, lojas_com_estoque=0))
            continue
        dia = com.groupby(["bandeira", "cod_produto"], as_index=False).agg(
            unidades=("estoque", "sum"), valor=("valor", "sum"),
            lojas_com_estoque=("loja", "nunique"),
        )
        dia.insert(0, "data", com["data"].iloc[0])
        partes.append(dia)
    if not partes:
        return pd.DataFrame(columns=["data", "bandeira", "cod_produto", "unidades", "valor",
                                     "lojas_com_estoque"])
    return pd.concat(partes, ignore_index=True)


def _evolucao(historico: pd.DataFrame, approved: pd.DataFrame) -> pd.DataFrame:
    """Total por dia para os itens de `approved` (só os que já tinham sido aprovados no dia)."""
    h = historico.merge(approved[["bandeira", "cod_produto"]], on=["bandeira", "cod_produto"])
    return h.groupby("data", as_index=False).agg(
        valor=("valor", "sum"), unidades=("unidades", "sum"),
        itens_com_estoque=("cod_produto", "nunique"),
    )


def _cabecalho(ws: Worksheet, colunas: list[str], linha: int = 1) -> None:
    for i, nome in enumerate(colunas, start=1):
        c = ws.cell(linha, i, nome)
        c.fill, c.font = _CABECALHO, Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")


def _escrever_tabela(ws: Worksheet, dados: pd.DataFrame, colunas: dict) -> None:
    """colunas = {coluna: (título, formato, largura)}; pinta a coluna Status."""
    _cabecalho(ws, [t for t, _, _ in colunas.values()])
    for i, (coluna, (_, formato, largura)) in enumerate(colunas.items(), start=1):
        ws.column_dimensions[get_column_letter(i)].width = largura
        for n, valor in enumerate(dados[coluna], start=2):
            celula = ws.cell(n, i, None if pd.isna(valor) else (
                valor.item() if hasattr(valor, "item") else valor))
            if formato:
                celula.number_format = formato
            celula.alignment = Alignment(wrap_text=True, vertical="top")
        if coluna == "status" and len(dados):
            faixa = f"{get_column_letter(i)}2:{get_column_letter(i)}{len(dados) + 1}"
            for texto, fundo in (("Pendente", _VERMELHO), ("Baixou", _VERDE), ("Zerado", _VERDE)):
                ws.conditional_formatting.add(
                    faixa, CellIsRule(operator="equal", formula=[f'"{texto}"'], fill=fundo,
                                      font=Font(bold=True)))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{max(len(dados) + 1, 2)}"


_COLUNAS_LOJA = {
    "nome": ("Loja", None, 30), "bandeira": ("Bandeira", None, 11),
    "status": ("Situação", None, 11), "itens_com_estoque": ("Itens ainda com estoque", "0", 14),
    "itens_aprovados": ("Itens aprovados", "0", 12), "unidades": ("Unidades", "#,##0", 11),
    "valor": ("Valor a custo (R$)", '"R$" #,##0', 16),
}
_COLUNAS_ITEM = {
    "produto": ("Produto", None, 42), "cod_produto": ("Código", None, 11),
    "bandeira": ("Bandeira", None, 11), "gerente": ("Gerente", None, 16),
    "comprador": ("Comprador", None, 20), "status": ("Situação", None, 11),
    "dias_desde_aprovacao": ("Dias desde a aprovação", "0", 12),
    "lojas_com_estoque": ("Lojas com estoque", "0", 10), "unidades": ("Unidades", "#,##0", 11),
    "valor": ("Valor a custo (R$)", '"R$" #,##0', 16),
    "lojas": ("Lojas que ainda não baixaram", None, 70),
}
_COLUNAS_EVOLUCAO = {
    "data": ("Dia", "dd/mm/yyyy", 12), "itens_com_estoque": ("Itens com estoque", "0", 14),
    "unidades": ("Unidades", "#,##0", 11), "valor": ("Valor a custo (R$)", '"R$" #,##0', 16),
}


def write_followup_workbook(
    approved: pd.DataFrame, stock: pd.DataFrame, historico: pd.DataFrame, caminho: Path,
    para: str, hoje: pd.Timestamp,
) -> Path:
    """Escreve o acompanhamento de estoque de um conjunto de itens aprovados."""
    lojas = store_table(stock, approved)
    itens = item_table(stock, approved, hoje)
    evolucao = _evolucao(historico, approved)
    pendentes = lojas[lojas["status"] == "Pendente"]

    livro = Workbook()
    resumo = livro.active
    resumo.title = "Resumo"
    resumo["A1"] = f"Acompanhamento de estoque dos itens aprovados · {para}"
    resumo["A1"].font = Font(bold=True, size=16)
    resumo["A2"] = f"Posição de {hoje:%d/%m/%Y}. Valor a custo (estoque x custo unitário)."
    kpis = [
        ("Itens aprovados", len(itens)),
        ("Itens já zerados em todas as lojas", int((itens["status"] == "Zerado").sum())),
        ("Itens ainda com estoque", int((itens["status"] == "Pendente").sum())),
        ("Lojas que ainda não baixaram", len(pendentes)),
        ("Valor parado a custo (R$)", float(itens["valor"].sum())),
    ]
    for i, (rotulo, valor) in enumerate(kpis, start=4):
        resumo.cell(i, 1, rotulo).font = Font(bold=True)
        resumo.cell(i, 2, valor)
    resumo["B8"].number_format = '"R$" #,##0'
    resumo.column_dimensions["A"].width = 38
    resumo.column_dimensions["B"].width = 18
    resumo["A10"] = "Lojas que ainda não baixaram o estoque (maior valor primeiro)"
    resumo["A10"].font = Font(bold=True)
    for i, linha in enumerate(pendentes.itertuples(), start=11):
        resumo.cell(i, 1, linha.nome)
        resumo.cell(i, 2, linha.itens_com_estoque).number_format = '0 "item(ns)"'
        resumo.cell(i, 3, linha.valor).number_format = '"R$" #,##0'
    if pendentes.empty:
        resumo["A11"] = "Todas as lojas já baixaram o estoque dos itens aprovados."

    _escrever_tabela(livro.create_sheet("Por loja"), lojas, _COLUNAS_LOJA)
    _escrever_tabela(livro.create_sheet("Por item"), itens, _COLUNAS_ITEM)
    _escrever_tabela(livro.create_sheet("Evolução"), evolucao, _COLUNAS_EVOLUCAO)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    livro.save(caminho)
    return caminho


def write_followups(
    approved: pd.DataFrame, stock: pd.DataFrame, historico: pd.DataFrame, pasta: Path,
    hoje: pd.Timestamp | None = None,
) -> list[dict]:
    """Gera o acompanhamento do dia para o diretor (tudo), cada gerente e cada comprador."""
    hoje = pd.Timestamp.today().normalize() if hoje is None else pd.Timestamp(hoje)
    if approved.empty:
        return []
    pacotes: list[dict] = []

    def gerar(papel: str, nome: str, parte: pd.DataFrame, subpasta: str) -> None:
        arquivo = free_path(pasta / subpasta / f"{_nome_de_arquivo(nome)}.xlsx")
        write_followup_workbook(parte, stock, historico, arquivo, nome, hoje)
        em_estoque = _estoque_dos_aprovados(stock, parte)
        pacote = {
            "papel": papel, "nome": nome, "arquivo": str(arquivo),
            "itens_aprovados": len(parte),
            "itens_com_estoque": int(em_estoque[["bandeira", "cod_produto"]]
                                     .drop_duplicates().shape[0]),
            "lojas_pendentes": int(em_estoque["loja"].nunique()),
            "valor_parado": float(em_estoque["valor"].sum()),
        }
        if papel == PAPEL_COMPRADOR:
            pacote["gerentes"] = sorted(parte["gerente"].unique())
        pacotes.append(pacote)

    gerar(PAPEL_DIRETOR, "Visão geral", approved, "Diretor")
    for papel, coluna, subpasta in ((PAPEL_GERENTE, "gerente", "Gerentes"),
                                    (PAPEL_COMPRADOR, "comprador", "Compradores")):
        for nome, parte in approved.groupby(coluna):
            gerar(papel, str(nome), parte, subpasta)
    return pacotes
