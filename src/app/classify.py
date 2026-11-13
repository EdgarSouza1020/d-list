"""Camadas 1 e 2: quadrante de cada SKU dentro do seu subgrupo e priorização da D-LIST.

Cada SKU é comparado só com os outros do MESMO subgrupo e da MESMA bandeira.
"""

import numpy as np
import pandas as pd

from app.curves import abc_classes
from app.maturity import EM_MATURACAO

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

ESTRELA = "estrela"
NICHO = "nicho"
ATENCAO = "atencao"
D_LIST = "d_list"
SEM_COMPARAVEIS = "sem_comparaveis"


def _percentis(comparaveis: pd.DataFrame) -> pd.DataFrame:
    """Posição de cada SKU no subgrupo em cada métrica. Sem venda fica no pior lugar."""
    grupo = comparaveis.groupby(SUBGRUPO)
    for metrica, coluna in PERCENTIS.items():
        valores = comparaveis[metrica].fillna(-np.inf)
        comparaveis[coluna] = valores.groupby([comparaveis[c] for c in SUBGRUPO]).rank(pct=True)
    comparaveis["skus_no_subgrupo"] = grupo["cod_produto"].transform("size")
    return comparaveis


def _limite_de_sugestoes(skus: pd.Series) -> pd.Series:
    por_percentual = np.floor(skus * MAX_SAIDA_POR_SUBGRUPO)
    return np.maximum(0, np.minimum(por_percentual, skus - MIN_FICAM_NO_SUBGRUPO))


def classify_items(metrics: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta quadrante, curva ABC, prioridade e a sugestão final de D-LIST.

    - Camada 1: quadrante pelo cruzamento de Venda R$ e Margem % (acima ou abaixo da mediana
      do subgrupo).
    - Camada 2: entre os D-LIST, prioridade "alta" para quem está no pior quartil (ou pior
      terço, em subgrupo pequeno) de Unidades e de Margem % ao mesmo tempo (giro baixo e
      margem baixa não se compensam). Margem cash não entra: ela já cai junto com o giro.
    - SKU em maturação não é avaliado nem entra na comparação.
    - Subgrupo com menos de 3 SKUs avaliáveis não tem comparação: vira `sem_comparaveis`.
    - O limite por subgrupo (25%, e sempre ficam 3) decide quantos viram sugestão.
    """
    df = metrics.copy()
    avaliaveis = df["estado"] != EM_MATURACAO
    comparaveis = _percentis(df[avaliaveis].copy())
    df = df.join(comparaveis[list(PERCENTIS.values()) + ["skus_no_subgrupo"]])
    df.loc[avaliaveis, "curva"] = abc_classes(
        df[avaliaveis], SUBGRUPO, "venda_media_mes"
    )

    venda_alta = df["pct_venda"] > 0.5
    margem_alta = df["pct_margem_pct"] > 0.5
    df["quadrante"] = np.select(
        [
            ~avaliaveis,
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

    df["sugerido_dlist"] = _apply_limit(df)
    df["motivo"] = [_motivo(linha) for linha in df.itertuples()]
    return df


def _apply_limit(df: pd.DataFrame) -> pd.Series:
    """Dos D-LIST de cada subgrupo, fica só o número permitido, começando pelos de prioridade
    alta e, dentro deles, pelos de menor venda."""
    candidatos = df[df["quadrante"] == D_LIST].copy()
    candidatos["_ordem"] = (candidatos["prioridade"] != "alta").astype(int)
    candidatos = candidatos.sort_values(["_ordem", "pct_venda", "pct_margem_pct"])
    posicao = candidatos.groupby(SUBGRUPO).cumcount() + 1
    limite = _limite_de_sugestoes(candidatos["skus_no_subgrupo"])
    aprovados = candidatos.index[posicao <= limite]
    return df.index.isin(aprovados)


def _motivo(linha) -> str:
    if linha.quadrante == EM_MATURACAO:
        return "Em maturação: avaliação ainda não começou"
    if linha.quadrante == SEM_COMPARAVEIS:
        return "Subgrupo com poucos SKUs para comparar"
    return (
        f"{linha.quadrante}: venda média R$ {linha.venda_media_mes:,.0f}/mês "
        f"(melhor que {linha.pct_venda:.0%} do subgrupo), margem {linha.margem_pct:.1%} "
        f"(melhor que {linha.pct_margem_pct:.0%}); {int(linha.skus_no_subgrupo)} SKUs no subgrupo"
    )


def add_strength(classified: pd.DataFrame) -> pd.DataFrame:
    """Força de cada sugestão, para decidir por onde começar a reunião.

    - forte: prioridade alta na Camada 2 e o mercado confirma
    - fraca: o mercado contesta, ou a prioridade é normal e o mercado não confirma
    - media: o resto
    """
    df = classified.copy()
    forte = (df["prioridade"] == "alta") & (df["sinal_mercado"] == "confirma")
    fraca = (df["sinal_mercado"] == "contesta") | (
        (df["prioridade"] != "alta") & (df["sinal_mercado"] != "confirma")
    )
    df["forca_sugestao"] = np.where(
        df["sugerido_dlist"], np.select([forte, fraca], ["forte", "fraca"], default="media"), ""
    )
    return df
