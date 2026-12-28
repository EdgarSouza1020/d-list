"""A lista de D-LIST para ler e filtrar no Excel (uso interno, em português). Fica em
data/output."""

import os
from pathlib import Path

import pandas as pd

from app.formato import rotulo_mercado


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
        "PMV nosso (R$)": d["pmv"].round(2),
        "PMV mercado (R$)": d["mercado_preco_medio"].round(2),
        "Índice de preço": d["price_index"].round(1),
        "% Venda em oferta (nosso)": (d["pct_venda_oferta"] * 100).round(1),
        "% Venda em oferta (mercado)": (d.get("mercado_pct_oferta", float("nan")) * 100).round(1),
        "Mercado": mercado,
        "Faturamento do item no mercado – 52 semanas (R$)": d["mercado_valor"].round(0),
        "Lojas ativas": d["lojas_ativas"],
        "Estoque (un.)": d["estoque_total"].round(0),
        "Estoque (R$ a custo)": d["valor_estoque"].round(0),
    })


def gravar_excel(tabela: pd.DataFrame, destino: Path) -> None:
    """Grava a lista em Excel com cabeçalho fixo e filtro. Se o arquivo estiver aberto no Excel,
    só avisa: a lista é uma conveniência e o resto da análise não depende dela."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    escrito = destino.with_name(f"temp_{destino.name}")
    try:
        with pd.ExcelWriter(escrito, engine="xlsxwriter") as excel:
            tabela.to_excel(excel, sheet_name="d_list", index=False)
            planilha = excel.sheets["d_list"]
            planilha.freeze_panes(1, 0)
            planilha.autofilter(0, 0, len(tabela), len(tabela.columns) - 1)
            planilha.set_column(0, len(tabela.columns) - 1, 16)
            planilha.set_column(3, 3, 42)  # produto
        os.replace(escrito, destino)
    except PermissionError:
        escrito.unlink(missing_ok=True)
        print(f"Aviso: {destino.name} está aberto no Excel e não foi atualizado.")
