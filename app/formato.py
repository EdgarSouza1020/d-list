"""Formatação para a tela: números no padrão brasileiro e cores das tabelas."""

import io
import re

import numpy as np
import pandas as pd

ROTULO_LISTA = {"principal": "Principal", "revisar": "Revisar", "outros": "Outros"}
ROTULO_MERCADO = {
    "confirma": "Também é fraco no mercado",
    "contesta": "Vende bem no mercado",
    "neutro": "Mercado neutro",
    "sem_dado": "Sem dado de mercado",
}

# Decil 1 (melhores) a 10 (piores): do verde ao vermelho
PALETA_DECIL = [
    "#63be7b", "#8acb7e", "#b1d580", "#d2de82", "#f0e684",
    "#ffeb84", "#fdd17f", "#fbb07a", "#f8896f", "#f8696b",
]
CORES_CURVA = {"A": "#c6efce", "B": "#ffeb9c", "C": "#ffc7ce"}
CORES_MIX = {"sim": "#c6efce", "não": "#ededed"}
_TEXTO = "color: #000; font-weight: 600; text-align: center"

COL_VENDA = "Venda no ano móvel (últimos 12 meses) (R$)"
COL_VAR_NOSSA = "Var. % da nossa venda (vs ano anterior)"
COL_VAR_MERCADO = "Var. % do mercado (vs ano anterior)"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_ano(data: pd.Timestamp) -> str:
    """'out/2026'."""
    return f"{MESES[data.month - 1]}/{data.year}"


def periodo_interno(mes_referencia: pd.Timestamp) -> dict[str, str]:
    """Os períodos dos dados internos a partir do último mês fechado: o ano móvel (12 meses) e
    os 12 meses anteriores, usados na variação."""
    fim = pd.Timestamp(mes_referencia)
    inicio = fim - pd.DateOffset(months=11)
    return {
        "ano_movel": f"{mes_ano(inicio)} a {mes_ano(fim)}",
        "ano_anterior": f"{mes_ano(inicio - pd.DateOffset(months=12))} a "
                        f"{mes_ano(fim - pd.DateOffset(months=12))}",
    }


def _milhar(texto: str) -> str:
    """'1,234.5' (formato americano) -> '1.234,5'."""
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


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


def estilo_subgrupo(sub: pd.DataFrame):
    """A tabela do subgrupo (nosso) com nomes de coluna, formatos e cores. `sub` vem de
    `dossie.tabela_subgrupo`. O item em análise fica em destaque e, em vermelho, os valores
    abaixo da mediana do subgrupo."""
    t = pd.DataFrame({
        "Posição (venda)": sub["posicao"],
        "Decil (1 melhor, 10 pior)": sub["decil"],
        "Curva ABC": sub["curva"],
        "Produto": sub["produto"],
        "Código": sub["cod_produto"],
        "Subgrupo (nosso)": sub["subgrupo"],
        "Categoria Scantrack do mercado": sub["mercado_categoria"],
        COL_VENDA: sub["venda"],
        "Qtde. vendida": sub["qtde"],
        "Margem %": sub["margem_pct"],
        "Meses com venda": sub["meses_com_venda"],
        "Mediana venda/mês (R$)": sub["venda_mediana_mes"],
        "Mediana de venda do subgrupo (R$)": sub["subgrupo_venda_mediana_mes"],
        "Mediana unidades/mês": sub["qtde_mediana_mes"],
        "Mediana de unidades do subgrupo": sub["subgrupo_qtde_mediana_mes"],
        "Mediana margem %/mês": sub["margem_pct_mediana_mes"],
        "Mediana de margem % do subgrupo": sub["subgrupo_margem_mediana_mes"],
        "Preço médio (R$)": sub["pmv"],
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
        .apply(abaixo("Mediana venda/mês (R$)", "Mediana de venda do subgrupo (R$)"),
               subset=["Mediana venda/mês (R$)"])
        .apply(abaixo("Mediana unidades/mês", "Mediana de unidades do subgrupo"),
               subset=["Mediana unidades/mês"])
        .apply(abaixo("Mediana margem %/mês", "Mediana de margem % do subgrupo"),
               subset=["Mediana margem %/mês"])
        .format({
            "Meses com venda": inteiro, COL_VENDA: brl, "Qtde. vendida": inteiro,
            "Margem %": percentual, "Mediana venda/mês (R$)": brl,
            "Mediana de venda do subgrupo (R$)": brl, "Preço médio (R$)": lambda v: brl(v, 2),
            "Mediana unidades/mês": inteiro, "Mediana de unidades do subgrupo": inteiro,
            "Mediana margem %/mês": percentual, "Mediana de margem % do subgrupo": percentual,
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
        "Categoria Scantrack do mercado": mkt["categoria"],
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
