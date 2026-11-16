"""Indicadores do compilado que abre cada planilha (primeira aba).

O universo de cada pessoa é a carteira dela: todos os SKUs avaliados do diretor, do gerente ou
do comprador. As sugestões de D-LIST são comparadas com esse universo.
"""

import pandas as pd

from app.evidence import PERFIL_ANTIGO, PERFIL_NOVO, PERFIL_VOLTOU, product_profile

AVALIADOS = ("estrela", "nicho", "atencao", "d_list")


def _percentual(parte: float, total: float) -> float:
    return parte / total if total > 0 else 0.0


def scope_kpis(
    result: pd.DataFrame, listadas: pd.DataFrame, as_of: pd.Timestamp,
    pareceres: pd.DataFrame | None = None,
) -> dict:
    """Números do compilado para um conjunto de SKUs.

    `result` é a classificação completa do escopo (para o universo avaliado) e `listadas` são as
    sugestões que precisam de decisão. `pareceres` (opcional) traz o parecer dos compradores
    (colunas bandeira, cod_produto, parecer).
    """
    avaliados = result[result["quadrante"].isin(AVALIADOS)]
    venda_total = avaliados["venda"].sum()
    estoque_total = avaliados["valor_estoque"].sum()
    perfis = (
        listadas.apply(product_profile, axis=1, as_of=as_of) if len(listadas)
        else pd.Series(dtype=str)
    )

    kpis = {
        "skus_avaliados": len(avaliados),
        "skus_no_quadrante_dlist": int((avaliados["quadrante"] == "d_list").sum()),
        "skus_para_decidir": len(listadas),
        "pct_do_portfolio": _percentual(len(listadas), len(avaliados)),
        "venda_impactada": float(listadas["venda"].sum()),
        "pct_da_venda": _percentual(listadas["venda"].sum(), venda_total),
        "margem_impactada": float(listadas["margem"].sum()),
        "estoque_parado": float(listadas["valor_estoque"].sum()),
        "pct_do_estoque": _percentual(listadas["valor_estoque"].sum(), estoque_total),
        "skus_sem_estoque": int((listadas["valor_estoque"] <= 0).sum()),
        "skus_novos": int((perfis == PERFIL_NOVO).sum()),
        "skus_voltaram": int((perfis == PERFIL_VOLTOU).sum()),
        "skus_antigos": int((perfis == PERFIL_ANTIGO).sum()),
    }
    if pareceres is not None:
        dados = listadas[["bandeira", "cod_produto"]].merge(
            pareceres[["bandeira", "cod_produto", "parecer"]], how="left",
            on=["bandeira", "cod_produto"],
        )
        kpis["pareceres_de_acordo"] = int((dados["parecer"] == "de acordo").sum())
        kpis["pareceres_discordo"] = int((dados["parecer"] == "discordo").sum())
        kpis["pareceres_pendentes"] = int(dados["parecer"].isna().sum())
    return kpis
