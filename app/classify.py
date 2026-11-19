"""Camadas 1 e 2: quadrante de cada SKU dentro do seu subgrupo e priorização da D-LIST.

Cada SKU é comparado só com os outros do MESMO subgrupo e da MESMA bandeira.
"""

import numpy as np
import pandas as pd

from app.curves import abc_classes
from app.maturity import EM_MATURACAO, MADURO

SUBGRUPO = ["bandeira", "grupo", "subgrupo"]

MIN_PEERS_QUARTIL = 8  # a partir daqui, "pior quartil" faz sentido
MIN_PEERS = 3  # abaixo disso não há com quem comparar
PIOR_FRACAO_QUARTIL = 0.25
PIOR_FRACAO_PEQUENO = 1 / 3  # subgrupos de 3 a 7 SKUs: o pior terço

MAX_SAIDA_POR_SUBGRUPO = 0.25  # no máximo 25% dos SKUs do subgrupo por rodada
MIN_FICAM_NO_SUBGRUPO = 3  # nunca deixar o subgrupo com menos de 3 SKUs

# métrica -> coluna do percentil (1 = melhor do subgrupo, perto de 0 = pior)
PERCENTIS = {
    "venda_media_mes": "pct_venda",
    "margem_pct": "pct_margem_pct",
    "margem_cash_media_mes": "pct_margem_cash",
    "qtde_media_mes": "pct_unidades",
}

COLUNAS_SUBGRUPO = [
    "skus_no_subgrupo", "posicao_venda_subgrupo", "decil_venda_subgrupo",
    "posicao_margem_subgrupo", "subgrupo_venda_mediana_mes", "subgrupo_qtde_mediana_mes",
    "subgrupo_margem_pct",
]
DECIS = 10
CURVA_PROTEGIDA = "A"  # item da curva A do subgrupo nunca é sugerido para a D-LIST

ESTRELA = "estrela"
NICHO = "nicho"
ATENCAO = "atencao"
D_LIST = "d_list"
SEM_COMPARAVEIS = "sem_comparaveis"

ROTULOS_QUADRANTE = {
    ESTRELA: "Estrela",
    NICHO: "Nicho",
    ATENCAO: "Atenção",
    D_LIST: "D-List",
    EM_MATURACAO: "Em maturação",
    SEM_COMPARAVEIS: "Sem comparáveis",
}


def decil(posicao: pd.Series, total) -> pd.Series:
    """Decil de 1 (melhores) a 10 (piores) a partir da posição (1 = o que mais vende).

    `total` é o número de itens (um valor ou uma coluna). Com menos de 10 itens alguns decis
    ficam vazios: é normal.
    """
    return np.ceil(posicao * DECIS / total).astype(int)


def _percentis(comparaveis: pd.DataFrame) -> pd.DataFrame:
    """Posição de cada SKU no subgrupo em cada métrica. Sem venda fica no pior lugar."""
    grupo = comparaveis.groupby(SUBGRUPO)
    for metrica, coluna in PERCENTIS.items():
        valores = comparaveis[metrica].fillna(-np.inf)
        comparaveis[coluna] = valores.groupby([comparaveis[c] for c in SUBGRUPO]).rank(pct=True)
    comparaveis["skus_no_subgrupo"] = grupo["cod_produto"].transform("size")
    # Posição no subgrupo: 1 = o melhor, igual ao número de itens = o pior
    for metrica, coluna in (("venda_media_mes", "posicao_venda_subgrupo"),
                            ("margem_pct", "posicao_margem_subgrupo")):
        valores = comparaveis[metrica].fillna(-np.inf)
        comparaveis[coluna] = valores.groupby([comparaveis[k] for k in SUBGRUPO]).rank(
            method="min", ascending=False
        ).astype(int)
    # Margem % do subgrupo: a margem total do subgrupo no ano móvel sobre a venda total dele
    venda_total = grupo["venda"].transform("sum")
    comparaveis["subgrupo_margem_pct"] = (
        grupo["margem"].transform("sum") / venda_total.where(venda_total > 0)
    )
    comparaveis["decil_venda_subgrupo"] = decil(
        comparaveis["posicao_venda_subgrupo"], comparaveis["skus_no_subgrupo"]
    )
    # Mediana (entre os itens) da mediana mensal de cada item: é o que a tela mostra
    for item, subgrupo in (("venda_mediana_mes", "subgrupo_venda_mediana_mes"),
                           ("qtde_mediana_mes", "subgrupo_qtde_mediana_mes")):
        comparaveis[subgrupo] = grupo[item].transform("median")
    return comparaveis


def _limite_de_sugestoes(skus: pd.Series) -> pd.Series:
    por_percentual = np.floor(skus * MAX_SAIDA_POR_SUBGRUPO)
    return np.maximum(0, np.minimum(por_percentual, skus - MIN_FICAM_NO_SUBGRUPO))


def classify_items(metrics: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta quadrante, curva ABC, prioridade e a sugestão final de D-LIST.

    - Camada 1: quadrante pelo cruzamento de Venda R$ (acima ou abaixo da mediana do subgrupo)
      e Margem % (acima ou abaixo da margem % do subgrupo, que é a margem total dele sobre a
      venda total).
    - Camada 2: entre os D-LIST, prioridade "alta" para quem está no pior quartil (ou pior
      terço, em subgrupo pequeno) de Unidades e de Margem % ao mesmo tempo (giro baixo e
      margem baixa não se compensam). Margem cash não entra: ela já cai junto com o giro.
    - SKU em maturação (menos de 90 dias) não é analisado nem entra na comparação.
    - Subgrupo com menos de 3 SKUs avaliáveis não tem comparação: vira `sem_comparaveis`.
    - A lista de D-LIST (`sugerido_dlist`) é a prioridade alta, menos os itens da curva A do
      subgrupo (exceção), dentro do limite por subgrupo (no máximo 25%, e sempre ficam 3).
    """
    df = metrics.copy()
    avaliaveis = df["estado"] == MADURO
    comparaveis = _percentis(df[avaliaveis].copy())
    df = df.join(comparaveis[list(PERCENTIS.values()) + COLUNAS_SUBGRUPO])
    df.loc[avaliaveis, "curva"] = abc_classes(
        df[avaliaveis], SUBGRUPO, "venda_media_mes"
    )

    venda_alta = df["pct_venda"] > 0.5
    # Margem alta = acima da margem % do subgrupo (margem total ÷ venda total dele). Sem venda
    # (margem vazia) ou subgrupo sem venda: a comparação é falsa, ou seja, margem baixa.
    margem_alta = df["margem_pct"] > df["subgrupo_margem_pct"]
    df["quadrante"] = np.select(
        [
            df["estado"] == EM_MATURACAO,
            df["skus_no_subgrupo"] < MIN_PEERS,
            venda_alta & margem_alta,
            ~venda_alta & margem_alta,
            venda_alta & ~margem_alta,
        ],
        [EM_MATURACAO, SEM_COMPARAVEIS, ESTRELA, NICHO, ATENCAO],
        default=D_LIST,
    )

    pequeno = df["skus_no_subgrupo"] < MIN_PEERS_QUARTIL
    fracao = np.where(pequeno, PIOR_FRACAO_PEQUENO, PIOR_FRACAO_QUARTIL)
    pior_margem = df["pct_margem_pct"] <= fracao
    pior_unidades = df["pct_unidades"] <= fracao
    df["prioridade"] = np.where(
        df["quadrante"] != D_LIST, "", np.where(pior_margem & pior_unidades, "alta", "normal")
    )

    # Exceção: item da curva A (os que juntos fazem 80% da venda do subgrupo) não é sugerido,
    # mesmo que cumpra os critérios. Ele não ocupa vaga do limite do subgrupo.
    df["protegido_curva_a"] = (df["prioridade"] == "alta") & (df["curva"] == CURVA_PROTEGIDA)
    df["sugerido_dlist"] = _apply_limit(df)
    df["motivo"] = [_motivo(linha) for linha in df.itertuples()]
    df.loc[df["protegido_curva_a"], "motivo"] += (
        ". Não entra na lista: é curva A do subgrupo (faz parte dos itens que somam 80% da venda)"
    )
    return df


def _apply_limit(df: pd.DataFrame) -> pd.Series:
    """A lista de D-LIST: os itens de prioridade alta (menos os da curva A), no máximo o número
    permitido em cada subgrupo, começando pelos de menor venda."""
    elegiveis = (df["prioridade"] == "alta") & ~df["protegido_curva_a"]
    candidatos = df[elegiveis].sort_values(["pct_venda", "pct_margem_pct"])
    posicao = candidatos.groupby(SUBGRUPO).cumcount() + 1
    limite = _limite_de_sugestoes(candidatos["skus_no_subgrupo"])
    aprovados = candidatos.index[posicao <= limite]
    return df.index.isin(aprovados)


_DESCRICAO_QUADRANTE = {
    ESTRELA: "vende bem e tem boa margem",
    NICHO: "vende pouco, mas com boa margem",
    ATENCAO: "vende bem, mas com margem baixa",
    D_LIST: "vende pouco e tem margem baixa",
}


def _motivo(linha) -> str:
    if linha.quadrante == EM_MATURACAO:
        return "Produto novo: ainda não completou o período de maturação"
    if linha.quadrante == SEM_COMPARAVEIS:
        return "Subgrupo com poucos itens: não há com quem comparar"
    margem = "sem margem" if pd.isna(linha.margem_pct) else f"margem de {linha.margem_pct:.1%}"
    return (
        f"{_DESCRICAO_QUADRANTE[linha.quadrante].capitalize()} "
        f"(vende R$ {linha.venda_media_mes:,.0f} por mês, {margem}) "
        f"em comparação com os outros {int(linha.skus_no_subgrupo)} itens do subgrupo"
    )
