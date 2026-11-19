"""O arquivo que o Qlik consome: as mesmas tabelas e a mesma lógica da tela, em tabelas planas.

Cada tabela traz `data_geracao` (a data em que a informação foi gerada) na primeira coluna.
Sai em dois formatos com o mesmo conteúdo: um Excel (`dlist_qlik.xlsx`, uma aba por tabela) e
uma pasta com um parquet por tabela (`qlik/`).

Tabelas:
- `lista_para_decidir`: os itens sugeridos, para ler e filtrar no Excel;
- `skus`: uma linha por SKU e bandeira, com tudo que a tela mostra do item e do subgrupo;
- `mercado`: o ranking de cada categoria do mercado, com o "está no nosso mix?";
- `vendas_mensais`: venda, unidades e margem de cada SKU por mês;
- `periodos`: os períodos que os números cobrem.
"""

import os

import pandas as pd

from app.classify import decil
from app.config import QLIK_DIR, QLIK_PATH
from app.data_io import gravar_parquet, temporario
from app.formato import periodo_interno, periodo_mercado, rotulo_mercado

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


def lista_legivel(classificacao: pd.DataFrame) -> pd.DataFrame:
    """Uma aba para LER e filtrar no Excel: a lista única de D-LIST, em português, com as mesmas
    medidas da tela (mediana mensal do item ao lado da mediana do subgrupo)."""
    d = classificacao[classificacao["sugerido_dlist"]].copy()
    d = d.sort_values(["bandeira", "valor_estoque"], ascending=[True, False])
    mercado = [rotulo_mercado(p, c) for p, c in zip(d["performance_mercado"], d["mercado_curva"])]
    return pd.DataFrame({
        "Bandeira": d["bandeira"],
        "Código do produto": d["cod_produto"],
        "Código de barras": d["cod_barras"],
        "Produto": d["produto"],
        "Departamento": d["departamento"],
        "Subgrupo": d["subgrupo"],
        "Comprador": d["comprador"],
        "Gerente": d["gerente"],
        "Itens no subgrupo": d["skus_no_subgrupo"],
        "Posição em venda no subgrupo": d["posicao_venda_subgrupo"],
        "Decil (1 melhor, 10 pior)": d["decil_venda_subgrupo"],
        "Curva ABC": d["curva"],
        "Mediana venda R$/mês": d["venda_mediana_mes"].round(0),
        "Mediana venda R$/mês (subgrupo)": d["subgrupo_venda_mediana_mes"].round(0),
        "Mediana unid./mês": d["qtde_mediana_mes"].round(1),
        "Mediana unid./mês (subgrupo)": d["subgrupo_qtde_mediana_mes"].round(1),
        "Margem % (ano móvel)": (d["margem_pct"] * 100).round(1),
        "Margem % do subgrupo": (d["subgrupo_margem_pct"] * 100).round(1),
        "Mercado": mercado,
        "Faturamento do item no mercado – 52 semanas (R$)": d["mercado_valor"].round(0),
        "Lojas ativas": d["lojas_ativas"],
        "Estoque (un.)": d["estoque_total"].round(0),
        "Estoque (R$ a custo)": d["valor_estoque"].round(0),
    })


def gravar(abas: dict[str, pd.DataFrame], data_geracao: pd.Timestamp) -> None:
    """Grava o Excel (uma aba por tabela) e um parquet por tabela, todos com `data_geracao` na
    primeira coluna. Grava em arquivo temporário e troca no fim: quem estiver lendo (o Qlik)
    nunca pega um arquivo pela metade."""
    abas = {nome: tabela.copy() for nome, tabela in abas.items()}
    for tabela in abas.values():
        tabela.insert(0, "data_geracao", data_geracao.normalize())

    for nome, tabela in abas.items():
        gravar_parquet(tabela, QLIK_DIR / f"{nome}.parquet")

    QLIK_PATH.parent.mkdir(parents=True, exist_ok=True)
    escrito = temporario(QLIK_PATH)
    try:
        with pd.ExcelWriter(escrito, engine="xlsxwriter", datetime_format="yyyy-mm-dd",
                            date_format="yyyy-mm-dd") as excel:
            for nome, tabela in abas.items():
                tabela.to_excel(excel, sheet_name=nome, index=False)
                planilha = excel.sheets[nome]
                planilha.freeze_panes(1, 0)
                planilha.autofilter(0, 0, len(tabela), len(tabela.columns) - 1)
                if nome == "lista_para_decidir":
                    planilha.set_column(0, len(tabela.columns) - 1, 16)
                    planilha.set_column(4, 4, 42)  # produto
        os.replace(escrito, QLIK_PATH)
    except PermissionError as erro:
        raise SystemExit(f"Feche o {QLIK_PATH.name} (aberto no Excel) e rode de novo.") from erro
