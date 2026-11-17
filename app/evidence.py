"""Justificativas em linguagem do dia a dia para a sugestão de D-LIST de um SKU.

Cada verificação é uma tupla (status, texto): "ok" confirma a sugestão, "alerta" pede atenção
antes de aprovar e "info" só dá contexto. Os textos evitam termos estatísticos (percentil,
quartil): falam em posição ("o 4º que menos vende entre 40 itens").
"""

import pandas as pd

from app import config

OK = "ok"
ALERTA = "alerta"
INFO = "info"


def _tem(valor) -> bool:
    return not pd.isna(valor)


def brl(valor: float, casas: int = 0) -> str:
    """R$ 26.786 / R$ 6,90 no padrão brasileiro."""
    texto = f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def pct(valor: float, casas: int = 0) -> str:
    """0,428 -> '42,8%' no padrão brasileiro."""
    return f"{valor * 100:.{casas}f}".replace(".", ",") + "%"


def numero(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def worst_position(percentil: float, total: int) -> int:
    """Posição do SKU contando de baixo para cima (1 = o pior) entre `total` itens."""
    return max(1, round(percentil * total))


def _posicao(percentil: float, total: int, pior: str, feminino: bool = False) -> str:
    """'é o pior', 'está entre os 3 piores' ou 'é o 7º pior' em linguagem corrida."""
    posicao = worst_position(percentil, total)
    artigo, ordinal = ("a", "ª") if feminino else ("o", "º")
    if posicao == 1:
        return f"é {artigo} pior {pior}"
    if posicao <= 3:
        return f"está entre {'as' if feminino else 'os'} {posicao} piores {pior}"
    return f"é {artigo} {posicao}{ordinal} pior {pior}"


def plural(quantidade: float, singular: str, plural_: str) -> str:
    """'1 loja' / '5 lojas'."""
    return f"{numero(quantidade)} {singular if round(quantidade) == 1 else plural_}"


def _performance(sku: pd.Series) -> list[tuple[str, str]]:
    meses, janela = int(sku["meses_com_venda"]), int(sku["meses_na_janela"])
    if meses == 0:
        return [(OK, f"Não vendeu nada nos {janela} meses avaliados.")]
    total = int(sku["skus_no_subgrupo"])
    itens = [
        (
            OK if sku["pct_venda"] <= 0.25 else INFO,
            f"Vende {brl(sku['venda_media_mes'])} por mês e "
            f"{_posicao(sku['pct_venda'], total, 'em venda', True)} entre os {total} itens do "
            "subgrupo.",
        ),
        (
            OK if sku["pct_unidades"] <= 0.25 else INFO,
            f"Sai {plural(sku['qtde_media_mes'], 'unidade', 'unidades')} por mês: "
            f"{_posicao(sku['pct_unidades'], total, 'giro')} do subgrupo.",
        ),
    ]
    if _tem(sku["margem_pct"]):
        negativa = " (vende abaixo do custo)" if sku["margem_pct"] < 0 else ""
        itens.append(
            (
                OK if sku["pct_margem_pct"] <= 0.25 else INFO,
                f"Margem de {pct(sku['margem_pct'], 1)}{negativa}: "
                f"{_posicao(sku['pct_margem_pct'], total, 'margem', True)} do subgrupo.",
            )
        )
    if janela > 0:
        itens.append(
            (
                OK if meses <= janela / 2 else INFO,
                f"Vendeu em {meses} de {janela} meses desde que passou a ser avaliado.",
            )
        )
    return itens


def _mercado(sku: pd.Series) -> list[tuple[str, str]]:
    if not _tem(sku["mercado_ranking"]):
        return [(INFO, "Não encontramos este item na pesquisa de mercado.")]
    posicao = f"posição {int(sku['mercado_ranking'])} de {int(sku['mercado_itens_categoria'])}"
    local = f"na categoria {sku['mercado_categoria']}"
    if sku["sinal_mercado"] == "confirma":
        itens = [(OK, f"O mercado também vende pouco dele: {posicao} {local}.")]
    elif sku["sinal_mercado"] == "contesta":
        itens = [(ALERTA, f"Atenção: no mercado ele vende bem ({posicao} {local}).")]
    else:
        itens = [(INFO, f"No mercado fica no meio da tabela: {posicao} {local}.")]
    if _tem(sku["mercado_crescimento"]):
        sentido = "mais" if sku["mercado_crescimento"] > 0 else "menos"
        itens.append(
            (
                ALERTA if sku["mercado_crescimento"] > 0.10 else INFO,
                f"No mercado o item vende {pct(abs(sku['mercado_crescimento']))} {sentido} "
                "que no ano anterior.",
            )
        )
    if _tem(sku["pmv"]) and _tem(sku["mercado_preco_medio"]) and sku["mercado_preco_medio"] > 0:
        diferenca = sku["pmv"] / sku["mercado_preco_medio"] - 1
        relacao = "acima" if diferenca > 0 else "abaixo"
        itens.append(
            (
                ALERTA if diferenca > 0.10 else INFO,
                f"Nosso preço médio ({brl(sku['pmv'], 2)}) está {pct(abs(diferenca))} {relacao} "
                f"do mercado ({brl(sku['mercado_preco_medio'], 2)}).",
            )
        )
    return itens


def _contexto(sku: pd.Series) -> list[tuple[str, str]]:
    if sku["valor_estoque"] > 0:
        return [
            (
                INFO,
                f"Temos {plural(sku['estoque_total'], 'unidade', 'unidades')} em "
                f"{plural(sku['lojas_com_estoque'], 'loja', 'lojas')}: "
                f"{brl(sku['valor_estoque'])} parados a custo.",
            )
        ]
    return [(INFO, "Não há estoque dele nas lojas hoje.")]


def build_evidence(sku: pd.Series) -> list[tuple[str, str]]:
    """Todas as verificações de um SKU, na ordem em que aparecem na tela."""
    return _performance(sku) + _mercado(sku) + _contexto(sku)


def build_summary(sku: pd.Series) -> str:
    """Uma frase com a conclusão, para quem não vai ler todas as verificações."""
    if int(sku["meses_com_venda"]) == 0:
        partes = ["não vendeu nada no período avaliado"]
    else:
        partes = ["vende pouco e tem margem baixa dentro do subgrupo"]
    if sku["sinal_mercado"] == "confirma":
        partes.append("o mercado também vende pouco dele")
    elif sku["sinal_mercado"] == "contesta":
        partes.append("mas no mercado ele vende bem, então vale conferir")
    if sku["valor_estoque"] > 0:
        partes.append(f"há {brl(sku['valor_estoque'])} parados em estoque")
    texto = "; ".join(partes)
    return texto[0].upper() + texto[1:] + "."


MESES_NOME = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
NOVO_ATE_MESES = 12  # primeira venda recente: o item ainda é "novo" no sortimento
PERFIL_NOVO = "Novo"
PERFIL_VOLTOU = "Voltou ao mix"
PERFIL_ANTIGO = "Antigo"
_LOJAS_NA_BANDEIRA = {b: len(lojas) for b, lojas in config.LOJAS_POR_BANDEIRA.items()}


def mes_ano(data: pd.Timestamp) -> str:
    """Timestamp -> 'jul/25'."""
    return f"{MESES_NOME[data.month - 1]}/{str(data.year)[2:]}"


def _meses_entre(inicio: pd.Timestamp, fim: pd.Timestamp) -> int:
    return (fim.year - inicio.year) * 12 + fim.month - inicio.month


def _avaliados(n: int) -> str:
    """'1 mês avaliado' / '5 meses avaliados'."""
    return f"{_plural_meses(n)} " + ("avaliado" if n == 1 else "avaliados")


def _plural_meses(n: int) -> str:
    return plural(n, "mês", "meses")


def product_profile(sku: pd.Series, as_of: pd.Timestamp) -> str:
    """Novo (entrou há menos de 12 meses), Voltou ao mix ou Antigo."""
    if sku["reentrada"]:
        return PERFIL_VOLTOU
    if sku["primeira_venda_confiavel"] and _meses_entre(
        sku["primeira_venda"], pd.Timestamp(as_of)
    ) <= NOVO_ATE_MESES:
        return PERFIL_NOVO
    return PERFIL_ANTIGO


def build_history(sku: pd.Series, as_of: pd.Timestamp) -> list[str]:
    """A história do produto no sortimento, em frases curtas."""
    as_of = pd.Timestamp(as_of)
    perfil = product_profile(sku, as_of)
    primeira, historica = sku["primeira_venda"], sku["primeira_venda_historica"]
    idade = _meses_entre(primeira, as_of)

    if perfil == PERFIL_VOLTOU:
        frases = [
            f"Vendia desde {mes_ano(historica)}, ficou um longo período sem vender e voltou "
            f"em {mes_ano(primeira)}: para o cálculo ele é tratado como item novo."
        ]
    elif perfil == PERFIL_NOVO:
        frases = [
            f"Item novo: entrou no sortimento em {mes_ano(primeira)} ({_plural_meses(idade)})."
        ]
    elif sku["primeira_venda_confiavel"]:
        frases = [f"Item antigo: vende desde {mes_ano(primeira)} ({_plural_meses(idade)})."]
    else:
        frases = [
            f"Item antigo: já vendia quando a base começa ({mes_ano(primeira)}); "
            "a data real de entrada é anterior."
        ]

    avaliados = int(sku["meses_avaliados"])
    frases.append(
        f"A avaliação começou em {mes_ano(sku['inicio_avaliacao'])}, depois dos 3 meses de "
        f"maturação; {_avaliados(avaliados)} até agora."
        if perfil != PERFIL_ANTIGO or sku["primeira_venda_confiavel"]
        else f"Avaliado nos últimos {int(sku['meses_na_janela'])} meses (o ano móvel inteiro)."
    )
    if perfil == PERFIL_NOVO and avaliados < 6:
        frases.append("Atenção: ainda é pouco tempo de avaliação para decidir.")

    ultimo_fechado = (as_of.replace(day=1) - pd.DateOffset(months=1)).normalize()
    if sku["ultima_venda"] < ultimo_fechado:
        frases.append(f"Última venda em {mes_ano(sku['ultima_venda'])}.")

    ativas = int(sku["lojas_ativas"])
    total = _LOJAS_NA_BANDEIRA[sku["bandeira"]]
    frases.append(f"Ativo em {ativas} de {total} lojas da {sku['bandeira']}.")
    return frases


def build_resume_block(sku: pd.Series) -> str:
    """Números do SKU lado a lado com a média do subgrupo, uma linha por indicador."""
    def margem(valor):
        return "sem dado" if pd.isna(valor) else pct(valor)

    if _tem(sku["mercado_ranking"]):
        periodo = sku["mercado_periodo"] if _tem(sku["mercado_periodo"]) else "sem dado"
        mercado = [
            f"Categoria do mercado: {sku['mercado_categoria']}",
            f"Período do mercado: {periodo}",
            f"Faturamento do item no mercado: {brl(sku['mercado_valor'])}",
            f"Faturamento da categoria no mercado: {brl(sku['mercado_valor_categoria'])}",
            f"Classificação do mercado: {sku['mercado_curva']}",
            f"Rank do mercado: {int(sku['mercado_ranking'])}º / "
            f"{int(sku['mercado_itens_categoria'])}",
        ]
    else:
        mercado = ["Mercado: item não encontrado na pesquisa"]
    linhas = [
        f"Subgrupo: {sku['subgrupo']} ({sku['departamento']} › {sku['grupo']})",
        f"Média de venda do produto: {brl(sku['venda_media_mes'])}",
        f"Média do subgrupo: {brl(sku['subgrupo_venda_media'])}",
        f"Margem do produto: {margem(sku['margem_pct'])}",
        f"Margem média do subgrupo: {margem(sku['subgrupo_margem_pct'])}",
        f"Venda unitária do produto: {numero(sku['qtde_media_mes'])}",
        f"Venda unitária do subgrupo: {numero(sku['subgrupo_qtde_media'])}",
        *mercado,
    ]
    return "\n".join(linhas)
