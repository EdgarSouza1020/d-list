"""Dossiê de um produto: as bases que sustentam cada número da sugestão.

Para conferir um item (por exemplo, quando alguém não confia na informação), o dossiê traz em
Excel: o ranking completo do subgrupo (curva ABC e decil, com o item destacado), o ranking
completo da categoria no mercado (idem), as vendas mês a mês e a conta de cada indicador.

Uso:
    python -m app.dossier 758990                 # um produto (todas as bandeiras em que existe)
    python -m app.dossier 758990 --bandeira "Rede Top"
    python -m app.dossier --prioridades          # um dossiê para cada prioridade da reunião
"""

import argparse
import re
import unicodedata
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app import config
from app.classify import ROTULOS_QUADRANTE
from app.decisions import load_decisions
from app.evidence import build_evidence, build_history, mes_ano
from app.metrics import WINDOW_MONTHS
from app.report import free_path, pending_priorities

DECIS = 10
_CABECALHO = PatternFill("solid", fgColor="C0141F")
_DESTAQUE = PatternFill("solid", fgColor="FFE699")
_ROTULO_LISTA = {"principal": "lista principal", "revisar": "para revisar", "outros": "outros"}
_NAO_COMPARA = ("em_maturacao", "poucos_dados", "sem_comparaveis")


def decile(posicao: pd.Series, total: int) -> pd.Series:
    """Decil de 1 (melhores) a 10 (piores) a partir da posição no ranking (1 = o que mais vende).

    Com menos de 10 itens alguns decis ficam vazios: é normal e está explicado no dossiê.
    """
    return np.ceil(posicao * DECIS / total).astype(int)


def subgroup_table(result: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    """Todos os itens comparáveis do subgrupo, na ordem de venda média mensal."""
    mesmo = (
        (result["bandeira"] == sku["bandeira"])
        & (result["grupo"] == sku["grupo"])
        & (result["subgrupo"] == sku["subgrupo"])
        & ~result["quadrante"].isin(_NAO_COMPARA)
    )
    t = result[mesmo].sort_values("venda_media_mes", ascending=False).copy()
    total = len(t)
    t["posicao"] = t["venda_media_mes"].rank(method="min", ascending=False).astype(int)
    t["decil"] = decile(t["posicao"], total)
    soma = t["venda_media_mes"].sum()
    t["participacao"] = t["venda_media_mes"] / soma if soma > 0 else 0.0
    t["acumulado"] = t["participacao"].cumsum()
    t["pos_unidades"] = t["qtde_media_mes"].rank(method="min", ascending=False).astype(int)
    t["pos_margem"] = (
        t["margem_pct"].fillna(-np.inf).rank(method="min", ascending=False).astype(int)
    )
    t["e_este"] = t["cod_produto"] == sku["cod_produto"]
    return t.reset_index(drop=True)


def market_table(market: pd.DataFrame, result: pd.DataFrame, sku: pd.Series) -> pd.DataFrame:
    """Todos os itens da categoria no mercado (mesmo canal), do que mais vende ao que menos."""
    na_categoria = (market["bandeira"] == sku["bandeira"]) & (
        market["categoria"] == sku["mercado_categoria"]
    )
    t = market[na_categoria].sort_values("ranking").copy()
    t["decil"] = decile(t["ranking"], len(t))
    t["acumulado"] = t["participacao"].cumsum()
    nossos = result[result["bandeira"] == sku["bandeira"]].drop_duplicates("cod_barras")
    subgrupo_por_barras = nossos.set_index(nossos["cod_barras"].astype(str))["subgrupo"]
    t["subgrupo_nosso"] = t["cod_barras"].astype(str).map(subgrupo_por_barras).fillna("-")
    t["no_nosso_mix"] = t["subgrupo_nosso"] != "-"
    t["e_este"] = t["cod_barras"].astype(str) == str(sku["cod_barras"])
    return t.reset_index(drop=True)


def monthly_table(series: pd.DataFrame, sku: pd.Series, as_of: pd.Timestamp) -> pd.DataFrame:
    """Vendas mês a mês do item, indicando quais meses entraram na conta."""
    t = series[
        (series["bandeira"] == sku["bandeira"]) & (series["cod_produto"] == sku["cod_produto"])
    ].sort_values("mes_ref").copy()
    ultimo = as_of.year * 12 + as_of.month - 1
    mes = t["mes_ref"].dt.year * 12 + t["mes_ref"].dt.month
    t["margem_pct"] = t["margem"] / t["venda"].where(t["venda"] > 0)
    t["pmv"] = t["venda"] / t["qtde"].where(t["qtde"] > 0)
    t["entra"] = (
        (mes > ultimo - WINDOW_MONTHS)
        & (t["mes_ref"] >= sku["inicio_avaliacao"])
        & (t["qtde"] > 0)
    )
    return t.reset_index(drop=True)


def period_summary(meses: pd.DataFrame) -> pd.DataFrame:
    """Totais do item por período, para conferir contra qualquer sistema: a janela usada na
    classificação, o ano corrente e cada ano anterior. Só meses fechados e com venda líquida."""
    def totais(rotulo: str, parte: pd.DataFrame) -> dict:
        vendendo = parte[parte["qtde"] > 0]
        venda, qtde, margem = parte["venda"].sum(), parte["qtde"].sum(), parte["margem"].sum()
        return {
            "periodo": rotulo, "venda": venda, "qtde": qtde, "margem": margem,
            "margem_pct": margem / venda if venda > 0 else np.nan,
            "pmv": venda / qtde if qtde > 0 else np.nan,
            "meses_com_venda": len(vendendo),
        }

    if meses.empty:
        return pd.DataFrame(
            columns=["periodo", "venda", "qtde", "margem", "margem_pct", "pmv", "meses_com_venda"]
        )
    ano_atual = meses["mes_ref"].dt.year.max()
    janela = meses[meses["entra"]]
    linhas = []
    if not janela.empty:
        linhas.append(totais(
            f"Janela da classificação ({mes_ano(janela['mes_ref'].min())} a "
            f"{mes_ano(janela['mes_ref'].max())})", janela))
    for ano in sorted(meses["mes_ref"].dt.year.unique(), reverse=True):
        parte = meses[meses["mes_ref"].dt.year == ano]
        rotulo = (
            f"Ano corrente ({mes_ano(parte['mes_ref'].min())} a {mes_ano(parte['mes_ref'].max())})"
            if ano == ano_atual else f"Ano {ano}"
        )
        linhas.append(totais(rotulo, parte))
    return pd.DataFrame(linhas)


def _cabecalho(ws: Worksheet, colunas: list[str], linha: int = 1) -> None:
    for indice, nome in enumerate(colunas, start=1):
        celula = ws.cell(linha, indice, nome)
        celula.fill = _CABECALHO
        celula.font = Font(bold=True, color="FFFFFF")
        celula.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[linha].height = 46


def _tabela(
    ws: Worksheet, dados: pd.DataFrame, colunas: dict[str, tuple[str, str | None, int]],
    destaque: pd.Series, linha_inicial: int = 1,
) -> None:
    """Escreve `dados` com as colunas {coluna: (título, formato, largura)} e destaca as linhas."""
    _cabecalho(ws, [titulo for titulo, _, _ in colunas.values()], linha_inicial)
    for indice, (coluna, (_, formato, largura)) in enumerate(colunas.items(), start=1):
        ws.column_dimensions[get_column_letter(indice)].width = largura
        for deslocamento, valor in enumerate(dados[coluna], start=1):
            celula = ws.cell(linha_inicial + deslocamento, indice)
            celula.value = None if pd.isna(valor) else (
                valor.item() if hasattr(valor, "item") else valor
            )
            if formato:
                celula.number_format = formato
            if coluna in _CENTRALIZADAS:
                celula.alignment = Alignment(horizontal="center")
            if destaque.iloc[deslocamento - 1]:
                celula.fill = _DESTAQUE
                celula.font = Font(bold=True)
    ws.freeze_panes = ws.cell(linha_inicial + 1, 1)
    ws.auto_filter.ref = (
        f"A{linha_inicial}:{get_column_letter(len(colunas))}{linha_inicial + len(dados)}"
    )


_CENTRALIZADAS = {
    "posicao", "decil", "curva", "quartil", "mix", "quadrante_rotulo", "pos_unidades",
    "pos_margem", "ranking", "meses_com_venda", "conta",
}
_COLUNAS_SUBGRUPO = {
    "posicao": ("Posição (venda)", "0", 11),
    "decil": ("Decil (1 melhor, 10 pior)", "0", 15),
    "curva": ("Curva ABC", None, 9),
    "produto": ("Produto", None, 44),
    "cod_produto": ("Código", None, 11),
    "subgrupo": ("Subgrupo (nosso)", None, 26),
    "mercado_categoria": ("Categoria Scantrack do mercado", None, 32),
    "venda": ("Venda na janela (R$)", '"R$" #,##0', 16),
    "meses_com_venda": ("Meses com venda", "0", 10),
    "venda_media_mes": ("Venda média/mês (R$)", '"R$" #,##0', 16),
    "participacao": ("% do subgrupo", "0.0%", 11),
    "acumulado": ("% acumulado", "0.0%", 11),
    "qtde_media_mes": ("Unid./mês", "#,##0", 10),
    "pos_unidades": ("Posição (unid.)", "0", 10),
    "margem_pct": ("Margem %", "0.0%", 10),
    "pos_margem": ("Posição (margem)", "0", 10),
    "quadrante_rotulo": ("Quadrante", None, 14),
}
_COLUNAS_MERCADO = {
    "ranking": ("Rank", "0", 8),
    "decil": ("Decil (1 melhor, 10 pior)", "0", 15),
    "curva": ("Curva ABC", None, 9),
    "item": ("Item", None, 46),
    "cod_barras": ("Cód. barras", None, 16),
    "categoria": ("Categoria Scantrack do mercado", None, 32),
    "subgrupo_nosso": ("Subgrupo (nosso), se está no mix", None, 28),
    "valor": ("Faturamento (R$)", '"R$" #,##0', 16),
    "participacao": ("% da categoria", "0.00%", 11),
    "acumulado": ("% acumulado", "0.0%", 11),
    "quartil": ("Quartil", "0", 8),
    "unidades": ("Unidades", "#,##0", 11),
    "preco_medio": ("Preço médio (R$)", '"R$" #,##0.00', 12),
    "crescimento": ("Cresc. vs ano ant.", "0%", 11),
    "mix": ("Está no nosso mix?", None, 12),
}
_COLUNAS_PERIODOS = {
    "periodo": ("Período", None, 44),
    "venda": ("Venda (R$)", '"R$" #,##0.00', 16),
    "qtde": ("Unidades", "#,##0", 11),
    "margem": ("Margem (R$)", '"R$" #,##0.00', 14),
    "margem_pct": ("Margem %", "0.00%", 11),
    "pmv": ("PMV (R$)", '"R$" #,##0.00', 11),
    "meses_com_venda": ("Meses com venda", "0", 12),
}
_COLUNAS_MESES = {
    "mes": ("Mês", None, 10),
    "venda": ("Venda (R$)", '"R$" #,##0.00', 14),
    "qtde": ("Unidades", "#,##0", 11),
    "margem": ("Margem (R$)", '"R$" #,##0.00', 14),
    "margem_pct": ("Margem %", "0.0%", 10),
    "pmv": ("PMV (R$)", '"R$" #,##0.00', 11),
    "conta": ("Entra na conta?", None, 14),
}


# Decil 1 (melhores) a 10 (piores): do verde ao vermelho
_PALETA_DECIL = [
    "63BE7B", "8ACB7E", "B1D580", "D2DE82", "F0E684",
    "FFEB84", "FDD17F", "FBB07A", "F8896F", "F8696B",
]
_VERDE, _AMARELO, _VERMELHO = ("C6EFCE", "006100"), ("FFEB9C", "7F6000"), ("FFC7CE", "9C0006")
_AZUL, _LARANJA, _CINZA = ("DDEBF7", "1F4E79"), ("FFD9B3", "833C0B"), ("EDEDED", "595959")
_CORES_CURVA = {"A": _VERDE, "B": _AMARELO, "C": _VERMELHO}
_CORES_QUADRANTE = {
    "Estrela": _VERDE, "Nicho": _AZUL, "Atenção": _LARANJA, "D-List": _VERMELHO,
}
_CORES_MIX = {"sim": _VERDE, "não": _CINZA}
_LINHA_DECIL = Border(top=Side(style="thin", color="404040"))


def _regras_de_texto(ws: Worksheet, intervalo: str, cores: dict[str, tuple[str, str]]) -> None:
    """Pinta a célula conforme o texto dela (curva, quadrante...)."""
    for texto, (fundo, letra) in cores.items():
        ws.conditional_formatting.add(
            intervalo,
            CellIsRule(
                operator="equal", formula=[f'"{texto}"'],
                fill=PatternFill("solid", bgColor=fundo), font=Font(color=letra, bold=True),
            ),
        )


def _formatar_ranking(ws: Worksheet, colunas: dict, linhas: int) -> None:
    """Formatação condicional das tabelas de ranking: cor por decil, uma linha separando um
    decil do outro e cores nas colunas de curva, quadrante e mix."""
    if linhas == 0:
        return
    nomes = list(colunas)

    def letra(nome: str) -> str:
        return get_column_letter(nomes.index(nome) + 1)

    ultima = linhas + 1
    decil = f"{letra('decil')}2:{letra('decil')}{ultima}"
    for valor, cor in enumerate(_PALETA_DECIL, start=1):
        ws.conditional_formatting.add(
            decil,
            CellIsRule(
                operator="equal", formula=[str(valor)],
                fill=PatternFill("solid", bgColor=cor), font=Font(bold=True, color="000000"),
            ),
        )
    if linhas > 1:  # linha fina no topo da primeira linha de cada decil
        coluna = letra("decil")
        ws.conditional_formatting.add(
            f"A3:{get_column_letter(len(nomes))}{ultima}",
            FormulaRule(formula=[f"${coluna}3<>${coluna}2"], border=_LINHA_DECIL),
        )
    for nome, cores in (("curva", _CORES_CURVA), ("quadrante_rotulo", _CORES_QUADRANTE),
                        ("mix", _CORES_MIX)):
        if nome in colunas:
            _regras_de_texto(ws, f"{letra(nome)}2:{letra(nome)}{ultima}", cores)


def _pergunta_resposta(ws: Worksheet, linhas: list[tuple[str, str]]) -> None:
    for titulo, texto in linhas:
        ws.append([titulo, texto])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        for coluna in (1, 2):
            ws.cell(ws.max_row, coluna).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 110


def _resumo(
    ws: Worksheet, sku: pd.Series, sub: pd.DataFrame, mercado: pd.DataFrame, as_of: pd.Timestamp
) -> None:
    ultimo = (as_of.replace(day=1) - pd.DateOffset(months=1)).normalize()
    inicio = max(
        sku["inicio_avaliacao"], ultimo - pd.DateOffset(months=WINDOW_MONTHS - 1)
    )
    eu = sub[sub["e_este"]]
    posicao = (
        f"{int(eu['posicao'].iloc[0])}º de {len(sub)} itens do subgrupo · decil "
        f"{int(eu['decil'].iloc[0])} de 10 · curva {eu['curva'].iloc[0]}"
        if not eu.empty
        else "Este item não entrou na comparação (produto novo, poucos meses de venda ou "
        "subgrupo pequeno demais)."
    )
    if mercado.empty or not mercado["e_este"].any():
        no_mercado = "Item não encontrado na pesquisa de mercado."
    else:
        m = mercado[mercado["e_este"]].iloc[0]
        no_mercado = (
            f"{int(m['ranking'])}º de {len(mercado)} itens da categoria · decil {int(m['decil'])} "
            f"de 10 · curva {m['curva']} · {sku['mercado_categoria']} · {sku['mercado_periodo']}"
        )
    ws["A1"] = f"{sku['cod_produto']} - {sku['produto']}"
    ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = (
        f"{sku['bandeira']} · código de barras {sku['cod_barras']} · "
        f"dossiê gerado em {as_of:%d/%m/%Y}"
    )
    ws.append([])
    _pergunta_resposta(
        ws,
        [
            ("Classificação interna (nosso cadastro)",
             f"Departamento: {sku['departamento']}  ›  Grupo: {sku['grupo']}  ›  "
             f"Subgrupo: {sku['subgrupo']}"),
            ("Categoria no mercado (Scantrack)",
             sku["mercado_categoria"] if pd.notna(sku["mercado_categoria"]) else "sem dado"),
            ("Posição no subgrupo", posicao),
            ("Posição no mercado", no_mercado),
            ("Janela de venda usada", f"{mes_ano(inicio)} a {mes_ano(ultimo)}: os últimos 12 "
             "meses fechados (a partir do fim da maturação do item), e não o ano calendário. "
             "A aba \"Conferência por período\" mostra a janela, o ano corrente e os anos "
             "anteriores lado a lado."),
            ("Quadrante / sugestão", f"{ROTULOS_QUADRANTE[sku['quadrante']]} · força: "
             f"{_ROTULO_LISTA.get(sku['lista'], 'não sugerido')} · prioridade: "
             f"{sku['prioridade'] or '-'}"),
        ],
    )
    ws.append([])
    if pd.isna(sku["skus_no_subgrupo"]):  # item que não foi julgado: não há verificações
        verificacoes = f"{sku['motivo']}."
    else:
        verificacoes = "\n".join(t for _, t in build_evidence(sku))
    _pergunta_resposta(ws, [("Verificações", verificacoes)])
    _pergunta_resposta(ws, [("História do produto", "\n".join(build_history(sku, as_of)))])
    ws.append([])
    ws.append(["Abas deste arquivo"])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    _pergunta_resposta(
        ws,
        [
            ("Conferência por período", "Venda, unidades, margem e meses com venda da janela da "
             "classificação, do ano corrente e de cada ano anterior."),
            ("Subgrupo", "Ranking de todos os itens comparados com este, com a curva ABC e o "
             "decil. A linha amarela é o item."),
            ("Mercado", "Ranking de todos os itens da mesma categoria na pesquisa de mercado."),
            ("Vendas mensais", "Mês a mês do item, indicando os meses que entram na conta."),
            ("Como ler", "Como cada indicador é calculado."),
        ],
    )


def _como_ler(ws: Worksheet, sub_total: int) -> None:
    _pergunta_resposta(
        ws,
        [
            ("Venda média/mês", "Soma da venda dos meses em que o item vendeu, dividida pelo "
             "número desses meses. Mês sem venda (ruptura) não derruba a média."),
            ("Janela", "Últimos 12 meses fechados, só a partir de 3 meses depois da primeira "
             "venda do item (maturação)."),
            ("Posição", "1 = o que mais vende. Itens com o mesmo valor dividem a posição."),
            ("Decil", "Divide o ranking em 10 partes iguais: decil 1 são os 10% que mais "
             "vendem e decil 10 os 10% que menos vendem. Com poucos itens alguns decis ficam "
             f"vazios (este subgrupo tem {sub_total} itens)."),
            ("Curva ABC", "Itens ordenados do maior para o menor; A reúne os que somam até "
             "80% da venda do subgrupo, B até 95% e C o restante."),
            ("Subgrupo", "Só são comparados itens do mesmo grupo e subgrupo e da mesma "
             "bandeira."),
            ("Cores", "Decil: do verde (decil 1, os que mais vendem) ao vermelho (decil 10, os "
             "que menos vendem); uma linha fina escura separa um decil do outro. Curva: A verde, "
             "B amarela, C vermelha. Quadrante: Estrela verde, Nicho azul, Atenção laranja e "
             "D-List vermelho. A linha amarela é o item analisado."),
            ("Mercado", "Pesquisa Scantrack: Rede Top é comparada com o canal varejo "
             "(L4L AS Int SC) e Preceiro com o atacado (L4L C&C Int SC). A curva do mercado "
             "usa o mesmo critério A/B/C, e o quartil divide a categoria em 4 partes."),
        ],
    )


def write_dossier(
    sku: pd.Series, result: pd.DataFrame, series: pd.DataFrame, market: pd.DataFrame,
    caminho: Path, as_of: pd.Timestamp | None = None,
) -> Path:
    """Escreve o dossiê de um produto em uma bandeira e devolve o caminho."""
    as_of = pd.Timestamp.today().normalize() if as_of is None else pd.Timestamp(as_of)
    sub = subgroup_table(result, sku)
    sub["quadrante_rotulo"] = sub["quadrante"].map(ROTULOS_QUADRANTE)
    tem_categoria = pd.notna(sku["mercado_categoria"])
    mercado = market_table(market, result, sku) if tem_categoria else market.iloc[0:0]
    if not mercado.empty:
        mercado["mix"] = np.where(mercado["no_nosso_mix"], "sim", "não")
    meses = monthly_table(series, sku, as_of)
    meses["mes"] = meses["mes_ref"].map(mes_ano)
    meses["conta"] = np.where(meses["entra"], "sim", "não")

    livro = Workbook()
    resumo = livro.active
    resumo.title = "Resumo"
    _resumo(resumo, sku, sub, mercado, as_of)
    periodos = period_summary(meses)
    _tabela(
        livro.create_sheet("Conferência por período"), periodos, _COLUNAS_PERIODOS,
        pd.Series(False, index=periodos.index),
    )
    aba_subgrupo = livro.create_sheet("Subgrupo")
    _tabela(aba_subgrupo, sub, _COLUNAS_SUBGRUPO, sub["e_este"])
    _formatar_ranking(aba_subgrupo, _COLUNAS_SUBGRUPO, len(sub))
    if mercado.empty:
        livro.create_sheet("Mercado")["A1"] = "Item sem categoria na pesquisa de mercado."
    else:
        aba_mercado = livro.create_sheet("Mercado")
        _tabela(aba_mercado, mercado, _COLUNAS_MERCADO, mercado["e_este"])
        _formatar_ranking(aba_mercado, _COLUNAS_MERCADO, len(mercado))
    _tabela(
        livro.create_sheet("Vendas mensais"), meses, _COLUNAS_MESES,
        pd.Series(False, index=meses.index),
    )
    _como_ler(livro.create_sheet("Como ler"), len(sub))
    caminho.parent.mkdir(parents=True, exist_ok=True)
    livro.save(caminho)
    return caminho


def file_name(sku: pd.Series) -> str:
    """'758990 - Requeijao Catupiry 410g Madeira Cremoso - Rede Top.xlsx' (sem caracteres
    proibidos em nome de arquivo)."""
    nome = unicodedata.normalize("NFKD", str(sku["produto"])).encode("ascii", "ignore").decode()
    nome = re.sub(r"[^A-Za-z0-9 .,-]+", " ", nome)
    nome = re.sub(r"\s+", " ", nome).strip()[:60]
    return f"{sku['cod_produto']} - {nome} - {sku['bandeira']}.xlsx"


def generate_dossiers(
    alvo: pd.DataFrame, result: pd.DataFrame, series: pd.DataFrame, market: pd.DataFrame,
    pasta: Path, as_of: pd.Timestamp | None = None,
) -> dict[tuple[str, str], Path]:
    """Gera um dossiê para cada linha de `alvo`, em pasta/<bandeira>/. Devolve
    {(bandeira, cod_produto): caminho}."""
    caminhos = {}
    for _, sku in alvo.iterrows():
        destino = free_path(pasta / sku["bandeira"] / file_name(sku))
        caminhos[(sku["bandeira"], sku["cod_produto"])] = write_dossier(
            sku, result, series, market, destino, as_of
        )
    return caminhos


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera o dossiê de um ou mais produtos.")
    parser.add_argument("cod_produto", nargs="?", help="código do produto (ex.: 758990)")
    parser.add_argument("--bandeira", choices=sorted(config.LOJAS_POR_BANDEIRA))
    parser.add_argument("--prioridades", action="store_true",
                        help="gera um dossiê para cada prioridade ainda sem decisão")
    args = parser.parse_args()
    if not args.cod_produto and not args.prioridades:
        parser.error("informe o código do produto ou use --prioridades")

    result = pd.read_parquet(config.RESULT_PATH)
    series = pd.read_parquet(config.SERIES_PATH)
    market = pd.read_parquet(config.MARKET_PATH)

    if args.prioridades:
        alvo = pending_priorities(result, load_decisions())
        # as prioridades não trazem todas as colunas por bandeira: pega a linha completa
        alvo = alvo[["bandeira", "cod_produto"]].merge(result, on=["bandeira", "cod_produto"])
    else:
        alvo = result[result["cod_produto"] == args.cod_produto.strip()]
        if args.bandeira:
            alvo = alvo[alvo["bandeira"] == args.bandeira]
    if alvo.empty:
        raise SystemExit("Produto não encontrado no resultado (pode estar fora do sortimento ativo"
                         " ou excluído pelas regras de elegibilidade).")

    pasta = config.OUTPUT_DIR / "dossies" / f"{date.today():%Y-%m-%d}"
    for caminho in generate_dossiers(alvo, result, series, market, pasta).values():
        print(caminho)


if __name__ == "__main__":
    main()
