"""Camadas 1 e 2: quadrante de cada SKU dentro do seu subgrupo e priorização da D-LIST.

Cada SKU é comparado só com os outros do MESMO subgrupo e da MESMA bandeira.
"""

import numpy as np
import pandas as pd

from app.curves import abc_classes
from app.maturity import EM_MATURACAO, MADURO, POUCOS_DADOS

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
    "skus_no_subgrupo", "subgrupo_venda_mediana", "subgrupo_qtde_mediana",
    "subgrupo_margem_mediana", "posicao_venda_subgrupo", "posicao_margem_subgrupo",
    "subgrupo_venda_mediana_mes", "subgrupo_qtde_mediana_mes", "subgrupo_margem_mediana_mes",
]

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
    POUCOS_DADOS: "Poucos meses de venda",
    SEM_COMPARAVEIS: "Sem comparáveis",
}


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
    # Mediana do subgrupo (o mesmo corte do quadrante), para comparar com o SKU
    comparaveis["subgrupo_venda_mediana"] = grupo["venda_media_mes"].transform("median")
    comparaveis["subgrupo_qtde_mediana"] = grupo["qtde_media_mes"].transform("median")
    comparaveis["subgrupo_margem_mediana"] = grupo["margem_pct"].transform("median")
    # Mediana (entre os itens) da mediana mensal de cada item: é o que a tela mostra
    for item, subgrupo in (("venda_mediana_mes", "subgrupo_venda_mediana_mes"),
                           ("qtde_mediana_mes", "subgrupo_qtde_mediana_mes"),
                           ("margem_pct_mediana_mes", "subgrupo_margem_mediana_mes")):
        comparaveis[subgrupo] = grupo[item].transform("median")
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
    - SKU em maturação ou com poucos meses avaliados (menos de 3) não é analisado nem entra na
      comparação: ainda não há histórico suficiente.
    - Subgrupo com menos de 3 SKUs avaliáveis não tem comparação: vira `sem_comparaveis`.
    - O limite por subgrupo (25%, e sempre ficam 3) decide quantos viram sugestão.
    """
    df = metrics.copy()
    avaliaveis = df["estado"] == MADURO
    comparaveis = _percentis(df[avaliaveis].copy())
    df = df.join(comparaveis[list(PERCENTIS.values()) + COLUNAS_SUBGRUPO])
    df.loc[avaliaveis, "curva"] = abc_classes(
        df[avaliaveis], SUBGRUPO, "venda_media_mes"
    )

    venda_alta = df["pct_venda"] > 0.5
    margem_alta = df["pct_margem_pct"] > 0.5
    df["quadrante"] = np.select(
        [
            df["estado"] == EM_MATURACAO,
            ~avaliaveis,
            df["skus_no_subgrupo"] < MIN_PEERS,
            venda_alta & margem_alta,
            ~venda_alta & margem_alta,
            venda_alta & ~margem_alta,
        ],
        [EM_MATURACAO, POUCOS_DADOS, SEM_COMPARAVEIS, ESTRELA, NICHO, ATENCAO],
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


_DESCRICAO_QUADRANTE = {
    ESTRELA: "vende bem e tem boa margem",
    NICHO: "vende pouco, mas com boa margem",
    ATENCAO: "vende bem, mas com margem baixa",
    D_LIST: "vende pouco e tem margem baixa",
}


def _motivo(linha) -> str:
    if linha.quadrante == EM_MATURACAO:
        return "Produto novo: ainda não completou o período de maturação"
    if linha.quadrante == POUCOS_DADOS:
        return "Poucos meses de venda avaliados: ainda não dá para analisar o desempenho"
    if linha.quadrante == SEM_COMPARAVEIS:
        return "Subgrupo com poucos itens: não há com quem comparar"
    margem = "sem margem" if pd.isna(linha.margem_pct) else f"margem de {linha.margem_pct:.1%}"
    return (
        f"{_DESCRICAO_QUADRANTE[linha.quadrante].capitalize()} "
        f"(vende R$ {linha.venda_media_mes:,.0f} por mês, {margem}) "
        f"em comparação com os outros {int(linha.skus_no_subgrupo)} itens do subgrupo"
    )


LISTA_PRINCIPAL, LISTA_REVISAR, LISTA_OUTROS = "principal", "revisar", "outros"


MERCADO_CONTESTA, MERCADO_CONFIRMA, MERCADO_IGNORA = "contesta", "confirma", "ignora"


def add_list(classified: pd.DataFrame, mercado: str = MERCADO_CONTESTA) -> pd.DataFrame:
    """Em qual lista cada sugestão entra (coluna `lista`).

    - principal: prioridade alta (pior quartil em giro e em margem) e o mercado não impede.
      É a lista que vai para decisão.
    - revisar: prioridade alta, mas o mercado impede (o item vende bem lá). O problema pode ser
      nosso (preço, exposição, ruptura): vale conferir antes de decidir.
    - outros: as demais sugestões, que não são prioridade.

    `mercado` define como o mercado entra (a tela usa isso para testar a regra):
    - "contesta" (padrão): só o mercado dizer que o item vende bem manda para "revisar";
    - "confirma": o mercado precisa confirmar que o item é fraco (a regra rígida de antes);
    - "ignora": o mercado não influencia.
    """
    if mercado not in (MERCADO_CONTESTA, MERCADO_CONFIRMA, MERCADO_IGNORA):
        raise ValueError(f"Modo de mercado desconhecido: {mercado}")
    df = classified.copy()
    alta = df["prioridade"] == "alta"
    impede = {
        MERCADO_CONTESTA: df["sinal_mercado"] == "contesta",
        MERCADO_CONFIRMA: df["sinal_mercado"] != "confirma",
        MERCADO_IGNORA: pd.Series(False, index=df.index),
    }[mercado]
    lista = np.select(
        [alta & ~impede, alta & impede], [LISTA_PRINCIPAL, LISTA_REVISAR], default=LISTA_OUTROS
    )
    df["lista"] = np.where(df["sugerido_dlist"], lista, "")
    return df
