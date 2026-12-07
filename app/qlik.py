"""O arquivo que o Qlik consome: as mesmas tabelas e a mesma lógica da tela, em tabelas planas.

Cada tabela é um arquivo parquet, com `data_geracao` (a data em que a informação foi gerada) na
primeira coluna e também no nome do arquivo (`skus_2026-11-23.parquet`), gravado na pasta
`D_LIST_QLIK_DIR` (veja app/config.py).

Tabelas:
- `skus`: uma linha por SKU e bandeira, com tudo que a tela mostra do item e do subgrupo;
- `mercado`: o ranking de cada categoria do mercado, com o "está no nosso mix?";
- `vendas_mensais`: venda, unidades e margem de cada SKU por mês;
- `periodos`: os períodos que os números cobrem.
"""

from pathlib import Path

import pandas as pd

from app import config
from app.classify import decil
from app.data_io import gravar_parquet
from app.fetch import FetchError, ensure_mounted
from app.formato import periodo_interno, periodo_mercado

# coluna interna -> nome no arquivo do Qlik
SKU_COLUNAS = {
    "chave_sku": "chave_sku",
    "mes_referencia": "mes_referencia",
    "bandeira": "bandeira",
    "cod_produto": "cod_produto",
    "cod_barras": "cod_barras",
    "produto": "produto",
    "departamento": "departamento",
    "grupo": "grupo",
    "subgrupo": "subgrupo",
    "comprador": "comprador",
    "gerente": "gerente",
    "sugerido_dlist": "na_dlist",
    "protegido_curva_a": "protegido_curva_a",
    "quadrante": "quadrante",
    "prioridade": "prioridade",
    "motivo": "motivo",
    "skus_no_subgrupo": "skus_no_subgrupo",
    "posicao_venda_subgrupo": "posicao_venda_subgrupo",
    "decil_venda_subgrupo": "decil_venda_subgrupo",
    "curva": "curva_abc",
    "posicao_margem_subgrupo": "posicao_margem_subgrupo",
    "venda": "venda_ano_movel",
    "qtde": "qtde_ano_movel",
    "margem_pct": "margem_pct_ano_movel",
    "subgrupo_margem_pct": "subgrupo_margem_pct",
    "meses_com_venda": "meses_com_venda",
    "venda_media_mes": "venda_media_mes",
    "venda_mediana_mes": "venda_mediana_mes",
    "subgrupo_venda_mediana_mes": "subgrupo_venda_mediana_mes",
    "qtde_mediana_mes": "qtde_mediana_mes",
    "subgrupo_qtde_mediana_mes": "subgrupo_qtde_mediana_mes",
    "pmv": "preco_medio",
    "price_index": "price_index",
    "var_venda_pct": "var_venda_pct",
    "mercado_crescimento": "var_mercado_pct",
    "performance_mercado": "performance_mercado",
    "mercado_categoria": "mercado_categoria",
    "mercado_ranking": "mercado_ranking",
    "mercado_itens_categoria": "mercado_itens_categoria",
    "mercado_curva": "mercado_curva",
    "mercado_valor": "mercado_valor",
    "mercado_unidades": "mercado_unidades",
    "mercado_preco_medio": "mercado_preco_medio",
    "mercado_periodo": "mercado_periodo",
    "primeira_venda": "primeira_venda",
    "situacao_novo": "situacao_novo",
    "alerta_maturacao": "alerta_maturacao",
    "lojas_ativas": "lojas_ativas",
    "estoque_total": "estoque_total",
    "valor_estoque": "valor_estoque",
}


def tabela_skus(classificacao: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por SKU e bandeira com tudo que a tela mostra do item e do subgrupo."""
    return classificacao[list(SKU_COLUNAS)].rename(columns=SKU_COLUNAS)


def tabela_mercado(mercado: pd.DataFrame, classificacao: pd.DataFrame) -> pd.DataFrame:
    """O ranking de cada categoria do mercado. `no_nosso_mix` diz se o código de barras é de um
    item nosso (na mesma bandeira); nesse caso `subgrupo_nosso` e `chave_sku` ligam com `skus`."""
    nossos = classificacao.drop_duplicates(["bandeira", "cod_barras"])[
        ["bandeira", "cod_barras", "subgrupo", "chave_sku"]
    ].rename(columns={"subgrupo": "subgrupo_nosso"})
    t = mercado.merge(nossos, on=["bandeira", "cod_barras"], how="left")
    t["no_nosso_mix"] = t["chave_sku"].notna().map({True: "sim", False: "não"})
    t["decil"] = decil(t["ranking"], t["itens_categoria"])
    return t[[
        "bandeira", "categoria", "cod_barras", "item", "periodo", "ranking", "itens_categoria",
        "decil", "curva", "valor", "unidades", "preco_medio", "crescimento", "participacao",
        "no_nosso_mix", "subgrupo_nosso", "chave_sku",
    ]].rename(columns={
        "periodo": "periodo_mercado", "curva": "curva_abc", "valor": "faturamento",
        "crescimento": "var_mercado_pct",
    })


def tabela_funil_previo(previas: pd.DataFrame) -> pd.DataFrame:
    """De onde vêm os itens analisados: quantos itens (SKU x bandeira) sobram depois de cada
    filtro que vem antes da análise. `ordem` dá a sequência das etapas."""
    return previas.sort_values(["ordem", "bandeira"]).reset_index(drop=True)


def tabela_vendas_mensais(vendas_mensais: pd.DataFrame) -> pd.DataFrame:
    """Venda, unidades e margem de cada SKU por mês (meses fechados)."""
    t = vendas_mensais.copy()
    t.insert(0, "chave_sku", t["bandeira"] + "|" + t["cod_produto"].astype(str))
    return t


def tabela_periodos(mes_referencia: pd.Timestamp, periodo_bruto: str | None) -> pd.DataFrame:
    """Os períodos que os números cobrem (uma linha)."""
    fim = pd.Timestamp(mes_referencia)
    texto = periodo_interno(fim)
    return pd.DataFrame([{
        "ano_movel_inicio": fim - pd.DateOffset(months=11),
        "ano_movel_fim": fim,
        "ano_movel": texto["ano_movel"],
        "ano_anterior": texto["ano_anterior"],
        "mercado_periodo_original": periodo_bruto,
        "mercado_periodo": periodo_mercado(periodo_bruto),
    }])


FORMATO_DATA_NO_NOME = "%Y-%m-%d"  # skus_2026-11-23.parquet


def nome_do_arquivo(tabela: str, data_geracao: pd.Timestamp) -> str:
    """Nome do arquivo de uma tabela, com a data de geração: 'skus_2026-11-23.parquet'."""
    return f"{tabela}_{data_geracao:{FORMATO_DATA_NO_NOME}}.parquet"


def gravar(
    abas: dict[str, pd.DataFrame], data_geracao: pd.Timestamp, destino: Path | None = None
) -> Path:
    """Grava um parquet por tabela em `destino` (padrão: `config.QLIK_DIR`), todos com
    `data_geracao` na primeira coluna e a data de geração no nome (`skus_2026-11-23.parquet`).
    Rodar de novo no mesmo dia substitui os arquivos do dia; os de outros dias ficam como estão.
    Cada arquivo é gravado em um temporário e trocado no fim, então quem estiver lendo (o Qlik)
    nunca pega um arquivo pela metade. A tabela `periodos` vai por último.

    Se a pasta não puder ser escrita (rede fora do ar, sem permissão), para com uma mensagem
    clara. Os arquivos de trabalho da tela já estão gravados nesse ponto.
    """
    if destino is None:
        try:
            ensure_mounted(config.QLIK_MOUNT_POINT)
        except (FetchError, OSError) as erro:
            raise SystemExit(f"A pasta do Qlik não está disponível: {erro}") from erro
    destino = Path(destino or config.QLIK_DIR)
    abas = {nome: tabela.copy() for nome, tabela in abas.items()}
    for tabela in abas.values():
        tabela.insert(0, "data_geracao", data_geracao.normalize())
    ordem = sorted(abas, key=lambda nome: nome == "periodos")
    try:
        for nome in ordem:
            gravar_parquet(abas[nome], destino / nome_do_arquivo(nome, data_geracao))
    except OSError as erro:
        raise SystemExit(
            f"Não consegui gravar o arquivo do Qlik em {destino}: {erro}. Confira se o caminho "
            "existe e se você tem permissão de escrita nele."
        ) from erro
    return destino
