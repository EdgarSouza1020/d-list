"""A visão sistêmica da análise: do total de itens até a lista de D-LIST.

Conta SKUs por bandeira (o mesmo produto nas duas bandeiras conta duas vezes), como o resto do
projeto. Serve para a tela, para os relatórios e para o e-mail.
"""

import pandas as pd

from app.classify import MIN_SKUS_SUBGRUPO

QUADRANTES = ("estrela", "nicho", "atencao", "d_list")
ROTULO_QUADRANTE = {"estrela": "Estrela", "nicho": "Nicho", "atencao": "Atenção",
                    "d_list": "D-List"}


def contagens(base: pd.DataFrame) -> dict:
    """Quantos itens há em cada etapa da análise, para o conjunto `base` (a rede toda, uma
    bandeira, a carteira de um comprador...)."""
    quadrante = base["quadrante"].value_counts()
    em_maturacao = int(quadrante.get("em_maturacao", 0))
    sem_comparaveis = int(quadrante.get("sem_comparaveis", 0))
    alta = int((base["prioridade"] == "alta").sum())
    protegidos = int(base["protegido_curva_a"].sum())
    na_dlist = int(base["sugerido_dlist"].sum())
    return {
        "total": len(base),
        "em_maturacao": em_maturacao,
        "sem_comparaveis": sem_comparaveis,
        "fora": em_maturacao + sem_comparaveis,
        "analisados": len(base) - em_maturacao - sem_comparaveis,
        **{q: int(quadrante.get(q, 0)) for q in QUADRANTES},
        "alta": alta,
        "protegidos": protegidos,
        "cortados_limite": alta - protegidos - na_dlist,
        "na_dlist": na_dlist,
    }


def linhas(c: dict) -> list[tuple[str, int, int]]:
    """As etapas, na ordem, como (rótulo, itens, nível de recuo)."""
    return [
        ("Itens no sortimento ativo", c["total"], 0),
        ("Fora da análise: em maturação (menos de 90 dias de venda)", c["em_maturacao"], 1),
        (f"Fora da análise: subgrupo com menos de {MIN_SKUS_SUBGRUPO} itens",
         c["sem_comparaveis"], 1),
        ("Itens analisados", c["analisados"], 0),
        ("Estrela: vende bem e dá margem", c["estrela"], 1),
        ("Nicho: vende pouco, mas dá margem", c["nicho"], 1),
        ("Atenção: vende bem, mas a margem é baixa", c["atencao"], 1),
        ("D-List: vende pouco e dá pouca margem", c["d_list"], 1),
        ("Dos D-List, no pior quartil em unidades e em margem", c["alta"], 2),
        ("Curva A do subgrupo: ficam no sortimento", c["protegidos"], 3),
        ("Cortados pelo limite de 25% por subgrupo", c["cortados_limite"], 3),
        ("Na lista de D-LIST", c["na_dlist"], 0),
    ]


def tabela(c: dict) -> pd.DataFrame:
    """As etapas em tabela: rótulo (com recuo), itens e % dos itens analisados."""
    analisados = c["analisados"]
    registros = []
    for rotulo, itens, nivel in linhas(c):
        dentro_da_analise = rotulo.startswith(("Estrela", "Nicho", "Atenção", "D-List",
                                               "Itens analisados"))
        registros.append({
            "etapa": "\u2003\u2003" * nivel + rotulo, "itens": itens,
            "pct": itens / analisados if analisados and dentro_da_analise else None,
        })
    return pd.DataFrame(registros)


def etapas_previas(etapas: list[tuple[str, pd.DataFrame]]) -> pd.DataFrame:
    """Quantos itens (SKU x bandeira) sobram depois de cada filtro que vem ANTES da análise.

    `etapas` = [(rótulo, vendas)], da base inteira até quem entra na análise. Cada `vendas` tem
    as colunas `bandeira` e `cod_produto`.
    """
    registros = []
    for ordem, (rotulo, vendas) in enumerate(etapas):
        contagem = vendas.drop_duplicates(["bandeira", "cod_produto"]).groupby("bandeira").size()
        registros += [{"bandeira": bandeira, "ordem": ordem, "etapa": rotulo, "itens": int(itens)}
                      for bandeira, itens in contagem.items()]
    return pd.DataFrame(registros, columns=["bandeira", "ordem", "etapa", "itens"])


def tabela_previa(previas: pd.DataFrame, bandeira: str | None = None) -> pd.DataFrame:
    """De onde vêm os itens: etapa, itens que sobram e quantos saíram nessa etapa."""
    dados = previas if bandeira in (None, "Todas") else previas[previas["bandeira"] == bandeira]
    por_etapa = dados.groupby(["ordem", "etapa"], as_index=False)["itens"].sum()
    por_etapa["sairam"] = (-por_etapa["itens"].diff()).where(por_etapa["ordem"] > 0)
    return por_etapa[["etapa", "itens", "sairam"]].reset_index(drop=True)


def por_bandeira(base: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por bandeira: analisados, cada quadrante e os itens na lista de D-LIST."""
    registros = []
    for bandeira, parte in base.groupby("bandeira"):
        c = contagens(parte)
        registros.append({"bandeira": bandeira, "total": c["total"], "analisados": c["analisados"],
                          "estrela": c["estrela"], "nicho": c["nicho"], "atencao": c["atencao"],
                          "d_list": c["d_list"], "na_dlist": c["na_dlist"]})
    return pd.DataFrame(registros)


def resumo_em_frase(c: dict) -> str:
    """'Foram analisados 9.136 itens: 2.282 estrela, ... Desses, 404 seguem para a D-LIST.'"""
    def n(valor):
        return f"{valor:,.0f}".replace(",", ".")

    return (
        f"Foram analisados {n(c['analisados'])} itens: {n(c['estrela'])} estrela, "
        f"{n(c['nicho'])} nicho, {n(c['atencao'])} atenção e {n(c['d_list'])} D-List. "
        f"Destes, {n(c['na_dlist'])} seguem para a lista de D-LIST."
    )
