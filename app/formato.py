"""Formatação para a tela: números no padrão brasileiro e cores das tabelas."""

import io
import re
import unicodedata

import numpy as np
import pandas as pd

AJUDA_MERCADO = (
    "Como o item vai no mercado (Nielsen), pela curva ABC dele dentro da categoria, que mede "
    "o faturamento:\n"
    "• Curva A = boa performance: junto com os outros A, faz 80% do faturamento da categoria.\n"
    "• Curva B = performance razoável: até 95% do faturamento.\n"
    "• Curva C = baixa performance: o resto, a cauda da categoria.\n"
    "• Sem dado de mercado: o código de barras não aparece na pesquisa."
)

# Decil 1 (melhores) a 10 (piores): do verde ao vermelho
PALETA_DECIL = [
    "#63be7b", "#8acb7e", "#b1d580", "#d2de82", "#f0e684",
    "#ffeb84", "#fdd17f", "#fbb07a", "#f8896f", "#f8696b",
]
CORES_CURVA = {"A": "#c6efce", "B": "#ffeb9c", "C": "#ffc7ce"}
CORES_MIX = {"sim": "#c6efce", "não": "#ededed"}
_TEXTO = "color: #000; font-weight: 600; text-align: center"

def nome_seguro(texto: str) -> str:
    """Nome seguro para arquivo: sem acento e sem caracteres proibidos."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    limpo = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 .,()&-]+", " ", texto)).strip()
    return limpo.rstrip(". ")


COL_VAR_NOSSA = "Var. % da nossa venda (ano móvel vs 12 meses anteriores)"
COL_VAR_MERCADO = "Var. % do mercado (período do mercado vs ano anterior)"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_ano(data: pd.Timestamp) -> str:
    """'out/2026'."""
    return f"{MESES[data.month - 1]}/{data.year}"


def mes_ano_curto(data: pd.Timestamp) -> str:
    """'out/26'."""
    return f"{MESES[data.month - 1]}/{str(data.year)[2:]}"


def periodo_interno(mes_referencia: pd.Timestamp) -> dict[str, str]:
    """Os períodos dos dados internos a partir do último mês fechado: o ano móvel (12 meses) e
    os 12 meses anteriores, usados na variação."""
    fim = pd.Timestamp(mes_referencia)
    inicio = fim - pd.DateOffset(months=11)
    return {
        "ano_movel": f"{mes_ano(inicio)} a {mes_ano(fim)}",
        "ano_movel_curto": f"{mes_ano_curto(inicio)} a {mes_ano_curto(fim)}",
        "ano_anterior": f"{mes_ano(inicio - pd.DateOffset(months=12))} a "
                        f"{mes_ano(fim - pd.DateOffset(months=12))}",
    }


def _milhar(texto: str) -> str:
    """'1,234.5' (formato americano) -> '1.234,5'."""
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


def rotulo_mercado(performance: str, curva) -> str:
    """'Boa performance no mercado | Curva A'. Sem dado, só o texto."""
    return performance if pd.isna(curva) else f"{performance} | Curva {curva}"


def inteiro(valor: float) -> str:
    return "-" if pd.isna(valor) else _milhar(f"{valor:,.0f}")


def brl(valor: float, casas: int = 0) -> str:
    return "-" if pd.isna(valor) else "R$ " + _milhar(f"{valor:,.{casas}f}")


def percentual(valor: float, sinal: bool = False) -> str:
    if pd.isna(valor):
        return "-"
    return _milhar(f"{valor * 100:+.1f}%" if sinal else f"{valor * 100:.1f}%")


def rotulo_posicao(posicao: float, total: int) -> str:
    """'25 de 29'."""
    return f"{int(posicao)} de {int(total)}"


def cor_decil(valor) -> str:
    if pd.isna(valor):
        return ""
    return f"background-color: {PALETA_DECIL[int(valor) - 1]}; {_TEXTO}"


def cor_curva(valor) -> str:
    cor = CORES_CURVA.get(valor)
    return f"background-color: {cor}; {_TEXTO}" if cor else ""


def cor_variacao(valor) -> str:
    """Verde quando cresceu, vermelho quando caiu."""
    if pd.isna(valor) or valor == 0:
        return ""
    return "color: #1e7a4c; font-weight: 600" if valor > 0 else "color: #c0141f; font-weight: 600"


def cor_mix(valor) -> str:
    cor = CORES_MIX.get(valor)
    return f"background-color: {cor}; {_TEXTO}" if cor else ""


_DESTAQUE = "background-color: #ffe699; color: #000; font-weight: 700"
_ABAIXO = "color: #c0141f; font-weight: 600"


def rotulos_subgrupo(periodo: str) -> dict[str, str]:
    """Os nomes das colunas da tabela do subgrupo. `periodo` é o ano móvel em texto curto (por
    exemplo 'nov/25 a out/26'): vai nos cabeçalhos para ninguém ter dúvida do que está vendo."""
    ano = f"ano móvel {periodo}"
    return {
        "venda": f"Venda total – {ano} (R$)",
        "qtde": f"Qtde. total vendida – {ano}",
        "margem": f"Margem % total – {ano}",
        "margem_sub": "Margem % do subgrupo",
        "meses": "Meses com venda (no ano móvel)",
        "venda_med": f"Mediana venda/mês – {ano} (R$)",
        "venda_sub": "Mediana do subgrupo: venda/mês (R$)",
        "qtde_med": f"Mediana unidades/mês – {ano}",
        "qtde_sub": "Mediana do subgrupo: unidades/mês",
        "preco": f"Preço médio – {ano} (R$)",
    }


def ajuda_subgrupo(periodo: str) -> dict[str, str]:
    """O texto que aparece ao passar o mouse no cabeçalho de cada coluna."""
    r = rotulos_subgrupo(periodo)
    ano = f"o ano móvel ({periodo})"
    return {
        r["venda"]: f"Soma da venda em R$ de {ano}.",
        r["qtde"]: f"Soma das unidades vendidas em {ano}. É o total do período, não é por mês.",
        r["margem"]: f"Margem total ÷ venda total de {ano}. É a margem do período inteiro (os "
        "meses que vendem mais pesam mais). É a margem que decide o quadrante.",
        r["margem_sub"]: "Margem total ÷ venda total do subgrupo no mesmo ano móvel (todos os "
        "itens comparados somados).",
        r["meses"]: "Quantos meses do ano móvel o item teve venda.",
        r["venda_med"]: f"Em cada mês de {ano} com venda, olha-se a venda do mês; esta é a "
        "mediana desses meses (o mês típico).",
        r["venda_sub"]: "Mediana, entre os itens do subgrupo, da coluna de mediana mensal.",
        r["qtde_med"]: "Mediana das unidades vendidas por mês (só meses com venda).",
        r["qtde_sub"]: "Mediana, entre os itens do subgrupo, da coluna de mediana mensal.",
        r["preco"]: f"Venda total ÷ unidades totais de {ano}.",
        COL_VAR_NOSSA: "Venda do ano móvel contra a dos 12 meses anteriores.",
        COL_VAR_MERCADO: "Faturamento do período do mercado contra o mesmo período do ano "
        "anterior (veja o quadro de períodos no topo).",
    }


def estilo_subgrupo(sub: pd.DataFrame, periodo: str = "12 meses"):
    """A tabela do subgrupo (nosso) com nomes de coluna, formatos e cores. `sub` vem de
    `dossie.tabela_subgrupo`. O item em análise fica em destaque e, em vermelho, os valores
    abaixo da mediana do subgrupo."""
    r = rotulos_subgrupo(periodo)
    t = pd.DataFrame({
        "Posição (venda)": sub["posicao"],
        "Decil (1 melhor, 10 pior)": sub["decil"],
        "Curva ABC": sub["curva"],
        "Produto": sub["produto"],
        "Código": sub["cod_produto"],
        "Subgrupo (nosso)": sub["subgrupo"],
        "Categoria Nielsen do mercado": sub["mercado_categoria"],
        r["venda"]: sub["venda"],
        r["qtde"]: sub["qtde"],
        r["margem"]: sub["margem_pct"],
        r["margem_sub"]: sub["subgrupo_margem_pct"],
        r["meses"]: sub["meses_com_venda"],
        r["venda_med"]: sub["venda_mediana_mes"],
        r["venda_sub"]: sub["subgrupo_venda_mediana_mes"],
        r["qtde_med"]: sub["qtde_mediana_mes"],
        r["qtde_sub"]: sub["subgrupo_qtde_mediana_mes"],
        r["preco"]: sub["pmv"],
        COL_VAR_NOSSA: sub["var_venda_pct"],
        COL_VAR_MERCADO: sub["mercado_crescimento"],
        "Price Index": sub["price_index"],
    })
    este = sub["e_este"].to_numpy()

    def abaixo(coluna: str, referencia: str):
        fraco = (t[coluna] < t[referencia]).to_numpy() & ~este
        return lambda _: np.where(fraco, _ABAIXO, "")

    def destacar(linha):
        return [_DESTAQUE if este[linha.name] else "" for _ in linha]

    return (
        t.style
        .apply(destacar, axis=1)
        .map(cor_decil, subset=["Decil (1 melhor, 10 pior)"])
        .map(cor_curva, subset=["Curva ABC"])
        .apply(abaixo(r["margem"], r["margem_sub"]), subset=[r["margem"]])
        .apply(abaixo(r["venda_med"], r["venda_sub"]), subset=[r["venda_med"]])
        .apply(abaixo(r["qtde_med"], r["qtde_sub"]), subset=[r["qtde_med"]])
        .format({
            r["venda"]: brl, r["qtde"]: inteiro, r["margem"]: percentual,
            r["margem_sub"]: percentual, r["meses"]: inteiro, r["venda_med"]: brl,
            r["venda_sub"]: brl, r["qtde_med"]: inteiro, r["qtde_sub"]: inteiro,
            r["preco"]: lambda v: brl(v, 2),
            COL_VAR_NOSSA: lambda v: percentual(v, sinal=True),
            COL_VAR_MERCADO: lambda v: percentual(v, sinal=True), "Price Index": inteiro,
        }, na_rep="-")
        .map(cor_variacao, subset=[COL_VAR_NOSSA, COL_VAR_MERCADO])
    )


def estilo_tabela_mercado(mkt: pd.DataFrame):
    """A tabela da categoria no mercado. `mkt` vem de `dossie.tabela_mercado`."""
    t = pd.DataFrame({
        "Rank": mkt["ranking"], "Decil (1 melhor, 10 pior)": mkt["decil"],
        "Curva ABC": mkt["curva"], "Item": mkt["item"], "Cód. barras": mkt["cod_barras"],
        "Categoria Nielsen do mercado": mkt["categoria"],
        "Subgrupo (nosso), se está no mix": mkt["subgrupo_nosso"],
        "Faturamento (R$)": mkt["valor"], "Unidades": mkt["unidades"],
        "Preço médio (R$)": mkt["preco_medio"], COL_VAR_MERCADO: mkt["crescimento"],
        "Está no nosso mix?": mkt["mix"],
    })
    este = mkt["e_este"].to_numpy()

    def destacar(linha):
        return [_DESTAQUE if este[linha.name] else "" for _ in linha]

    return (
        t.style
        .apply(destacar, axis=1)
        .map(cor_decil, subset=["Decil (1 melhor, 10 pior)"])
        .map(cor_curva, subset=["Curva ABC"])
        .map(cor_mix, subset=["Está no nosso mix?"])
        .format({
            "Faturamento (R$)": brl, "Unidades": inteiro, "Preço médio (R$)": lambda v: brl(v, 2),
            COL_VAR_MERCADO: lambda v: percentual(v, sinal=True),
        }, na_rep="-")
        .map(cor_variacao, subset=[COL_VAR_MERCADO])
    )


def periodo_mercado(texto) -> str:
    """Explica o valor da coluna `Periods` da base do mercado, por exemplo
    'ult 52 sem - até s45 08/11/26' -> 'últimas 52 semanas, até a semana 45 (08/11/26)'."""
    if pd.isna(texto):
        return "-"
    achou = re.match(r"\s*ult (\d+) sem - at. s(\d+) (\d\d/\d\d/\d\d)", str(texto))
    if not achou:
        return str(texto)
    semanas, semana, data = achou.groups()
    return f"últimas {semanas} semanas, até a semana {semana} ({data})"


def para_excel(tabela: pd.DataFrame) -> bytes:
    """A tabela como arquivo Excel (para o botão de baixar e conferir os números)."""
    saida = io.BytesIO()
    with pd.ExcelWriter(saida, engine="xlsxwriter") as excel:
        tabela.to_excel(excel, index=False, sheet_name="dados")
    return saida.getvalue()
