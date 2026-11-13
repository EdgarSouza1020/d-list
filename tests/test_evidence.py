import numpy as np
import pandas as pd

from app.evidence import ALERTA, OK, build_evidence


def _sku(**mudancas):
    base = {
        "venda_media_mes": 100.0, "pct_venda": 0.05, "qtde_media_mes": 4.0, "pct_unidades": 0.1,
        "margem_pct": 0.08, "pct_margem_pct": 0.1, "meses_com_venda": 3, "meses_na_janela": 12,
        "mercado_ranking": 900, "mercado_itens_categoria": 1000, "mercado_categoria": "CERVEJA",
        "mercado_curva": "C", "sinal_mercado": "confirma", "mercado_crescimento": np.nan,
        "pmv": 5.0, "mercado_preco_medio": 4.0, "valor_estoque": 0.0, "estoque_total": 0.0,
        "lojas_com_estoque": 0, "reentrada": False, "primeira_venda_confiavel": True,
    }
    base.update(mudancas)
    return pd.Series(base)


def _status(sku, trecho):
    return [s for s, t in build_evidence(sku) if trecho in t]


def test_item_ruim_em_tudo_tem_confirmacoes_de_desempenho_e_mercado():
    sku = _sku()

    assert _status(sku, "Venda de") == [OK]
    assert _status(sku, "Giro") == [OK]
    assert _status(sku, "Margem de") == [OK]
    assert _status(sku, "Vendeu em 3 dos 12") == [OK]
    assert _status(sku, "No mercado (") == [OK]


def test_mercado_crescendo_e_preco_acima_do_mercado_viram_alerta():
    sku = _sku(mercado_crescimento=0.30, pmv=6.0)

    assert _status(sku, "crescendo") == [ALERTA]
    assert _status(sku, "Nosso preço") == [ALERTA]


def test_sem_dado_de_mercado_so_informa():
    sku = _sku(mercado_ranking=np.nan)

    textos = [t for _, t in build_evidence(sku)]

    assert any("não aparece na base de mercado" in t for t in textos)


def test_estoque_parado_aparece_com_valor():
    sku = _sku(valor_estoque=1500.0, estoque_total=300.0, lojas_com_estoque=7)

    assert any("R$ 1,500 a custo" in t for _, t in build_evidence(sku))
