"""Verificações que apoiam (ou enfraquecem) a sugestão de D-LIST de um SKU.

Cada verificação é uma tupla (status, texto): "ok" confirma a sugestão, "alerta" pede atenção
antes de aprovar e "info" só dá contexto.
"""

import pandas as pd

OK = "ok"
ALERTA = "alerta"
INFO = "info"


def _tem(valor) -> bool:
    return not pd.isna(valor)


def _performance(sku: pd.Series) -> list[tuple[str, str]]:
    itens = [
        (
            OK if sku["pct_venda"] <= 0.25 else INFO,
            f"Venda de R$ {sku['venda_media_mes']:,.0f}/mês: melhor que "
            f"{sku['pct_venda']:.0%} dos SKUs do subgrupo.",
        ),
        (
            OK if sku["pct_unidades"] <= 0.25 else INFO,
            f"Giro de {sku['qtde_media_mes']:,.0f} un./mês: melhor que "
            f"{sku['pct_unidades']:.0%} do subgrupo.",
        ),
    ]
    if _tem(sku["margem_pct"]):
        itens.append(
            (
                OK if sku["pct_margem_pct"] <= 0.25 else INFO,
                f"Margem de {sku['margem_pct']:.1%}: melhor que "
                f"{sku['pct_margem_pct']:.0%} do subgrupo.",
            )
        )
    meses, janela = int(sku["meses_com_venda"]), int(sku["meses_na_janela"])
    if janela > 0:
        itens.append(
            (
                OK if meses <= janela / 2 else INFO,
                f"Vendeu em {meses} dos {janela} meses avaliados.",
            )
        )
    return itens


def _mercado(sku: pd.Series) -> list[tuple[str, str]]:
    if not _tem(sku["mercado_ranking"]):
        return [(INFO, "O código de barras não aparece na base de mercado.")]
    status = {"confirma": OK, "contesta": ALERTA}.get(sku["sinal_mercado"], INFO)
    itens = [
        (
            status,
            f"No mercado ({sku['mercado_categoria']}): posição {int(sku['mercado_ranking'])} de "
            f"{int(sku['mercado_itens_categoria'])}, curva {sku['mercado_curva']}.",
        )
    ]
    if _tem(sku["mercado_crescimento"]):
        sentido = "crescendo" if sku["mercado_crescimento"] > 0 else "caindo"
        itens.append(
            (
                ALERTA if sku["mercado_crescimento"] > 0.10 else INFO,
                f"No mercado a venda do item está {sentido} "
                f"({sku['mercado_crescimento']:+.0%} vs ano anterior).",
            )
        )
    if _tem(sku["pmv"]) and _tem(sku["mercado_preco_medio"]) and sku["mercado_preco_medio"] > 0:
        diferenca = sku["pmv"] / sku["mercado_preco_medio"] - 1
        itens.append(
            (
                ALERTA if diferenca > 0.10 else INFO,
                f"Nosso preço médio R$ {sku['pmv']:.2f} contra R$ "
                f"{sku['mercado_preco_medio']:.2f} do mercado ({diferenca:+.0%}).",
            )
        )
    return itens


def _contexto(sku: pd.Series) -> list[tuple[str, str]]:
    itens = []
    if sku["valor_estoque"] > 0:
        itens.append(
            (
                INFO,
                f"Estoque atual: {sku['estoque_total']:,.0f} un. em "
                f"{int(sku['lojas_com_estoque'])} lojas, R$ {sku['valor_estoque']:,.0f} a custo.",
            )
        )
    else:
        itens.append((INFO, "Sem estoque atual nas lojas."))
    if sku["reentrada"]:
        itens.append((INFO, "Voltou ao mix depois de uma pausa longa: o ciclo atual é recente."))
    if not sku["primeira_venda_confiavel"]:
        itens.append((INFO, "A primeira venda é anterior à base (2024): idade real desconhecida."))
    return itens


def build_evidence(sku: pd.Series) -> list[tuple[str, str]]:
    """Todas as verificações de um SKU, na ordem em que aparecem na tela."""
    return _performance(sku) + _mercado(sku) + _contexto(sku)
