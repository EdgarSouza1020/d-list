"""A análise completa: lê as bases, aplica a regra de negócio e grava o resultado.

Roda por `python main.py` e leva cerca de 2 minutos. Grava os parquets que a tela
(streamlit_app.py) lê e o arquivo do Qlik (veja app/qlik.py).
"""

import pandas as pd

from app import funil, lista, qlik
from app.classify import classify_items
from app.config import (
    FUNIL_PREVIO_PATH, INPUT_DIR, LISTA_PATH, MARKET_PATH, MERCADO_PATH, QLIK_DIR, RESULT_PATH,
    SERIES_PATH,
)
from app.data_io import gravar_parquet, list_input_files, load_data
from app.market import (
    attach_market_context,
    dedupe_market,
    market_performance,
    normalize_market,
    rank_in_category,
)
from app.maturity import classify_maturity
from app.dossie import indice_de_preco
from app.metrics import compute_metrics, variacao_anual
from app.novos import marcar_alertas, marcar_novos
from app.sales import (
    filter_eligible, keep_closed_months, normalize_sales, remove_excluded_departments,
)
from app.stock import keep_active_products, read_stock, stock_summary


def load_all_sales() -> pd.DataFrame:
    """Vendas mensais: o parquet que o gestor gera (vendas.parquet) ou, na falta dele, os
    Excel por ano (2024.xlsx, 2025.xlsx...)."""
    parquet = INPUT_DIR / "vendas.parquet"
    if parquet.exists():
        return normalize_sales(load_data(parquet))
    arquivos = list_input_files(INPUT_DIR, "20??.xlsx")
    return pd.concat([normalize_sales(load_data(a)) for a in arquivos], ignore_index=True)


def main() -> None:
    hoje = pd.Timestamp.today()

    bruto = load_all_sales()
    print(f"Vendas carregadas: {bruto['mes_ref'].min():%m/%Y} a {bruto['mes_ref'].max():%m/%Y}")
    sem_departamentos = remove_excluded_departments(bruto)

    # Só o que está ativo em alguma loja da bandeira: delistar é bloquear
    estoque = read_stock()
    ativos = keep_active_products(sem_departamentos, estoque)
    sales = filter_eligible(ativos)

    maturidade = classify_maturity(sales, as_of=hoje)
    metricas = compute_metrics(sales, maturidade, as_of=hoje)
    classificacao = classify_items(metricas)
    gravar_parquet(funil.etapas_previas([
        (f"Itens com venda na base (desde {bruto['mes_ref'].min():%m/%Y})", bruto),
        ("Sem Açougue e FLV", sem_departamentos),
        ("Ativos em alguma loja da bandeira (não bloqueados)", ativos),
        ("Com código de barras real e não pesáveis", sales),
        ("Com venda no ano móvel: entram na análise", metricas),
    ]), FUNIL_PREVIO_PATH)

    mercado = normalize_market(load_data(MERCADO_PATH))
    mercado = rank_in_category(dedupe_market(mercado))
    classificacao = market_performance(attach_market_context(classificacao, mercado))
    colunas_estoque = ["lojas_ativas", "estoque_total", "lojas_com_estoque", "valor_estoque"]
    classificacao = classificacao.merge(stock_summary(estoque), on=["bandeira", "cod_produto"],
                                        how="left")
    classificacao[colunas_estoque] = classificacao[colunas_estoque].fillna(0)

    # O alerta dos itens novos compara o ritmo de venda desde a entrada
    vendas_mensais = keep_closed_months(sales, hoje).groupby(
        ["bandeira", "cod_produto", "mes_ref"], as_index=False
    )[["venda", "qtde", "margem"]].sum()
    classificacao = marcar_alertas(marcar_novos(classificacao, hoje), vendas_mensais)
    variacao = variacao_anual(vendas_mensais, hoje)[["bandeira", "cod_produto", "var_venda_pct"]]
    classificacao = classificacao.merge(variacao, on=["bandeira", "cod_produto"], how="left")
    classificacao["price_index"] = indice_de_preco(
        classificacao["pmv"], classificacao["mercado_preco_medio"]
    )

    chave = classificacao["bandeira"] + "|" + classificacao["cod_produto"]
    classificacao.insert(0, "chave_sku", chave)
    mes_referencia = hoje.normalize().replace(day=1) - pd.DateOffset(months=1)
    classificacao.insert(1, "mes_referencia", mes_referencia)

    # O que a tela lê
    gravar_parquet(vendas_mensais, SERIES_PATH)
    gravar_parquet(mercado, MARKET_PATH)
    gravar_parquet(classificacao, RESULT_PATH)

    # A lista para ler no Excel (uso interno)
    lista.gravar_excel(lista.lista_legivel(classificacao), LISTA_PATH)

    # O que o Qlik lê: por último, porque é a pasta de rede
    periodos_mercado = classificacao["mercado_periodo"].dropna()
    qlik.gravar(
        {
            "skus": qlik.tabela_skus(classificacao),
            "mercado": qlik.tabela_mercado(mercado, classificacao),
            "vendas_mensais": qlik.tabela_vendas_mensais(vendas_mensais),
            "funil_previo": qlik.tabela_funil_previo(pd.read_parquet(FUNIL_PREVIO_PATH)),
            "periodos": qlik.tabela_periodos(
                mes_referencia, periodos_mercado.iloc[0] if len(periodos_mercado) else None
            ),
        },
        hoje,
    )

    print(classificacao[classificacao["sugerido_dlist"]].groupby("bandeira").size())
    print(f"Arquivos do Qlik gravados em: {QLIK_DIR}")


if __name__ == "__main__":
    main()
