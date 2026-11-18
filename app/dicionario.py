"""O que cada aba e cada coluna do arquivo do Qlik significa (vira a aba `dicionario`).

Um teste garante que toda coluna do arquivo está explicada aqui.
"""

import pandas as pd

ABAS = {
    "lista_para_decidir": "Para LER e filtrar no Excel. Só os itens sugeridos para sair do "
    "sortimento, cada um ao lado da mediana do seu subgrupo.",
    "skus": "Para o Qlik. Uma linha por SKU e bandeira com a classificação de TODOS os itens "
    "analisados (não só os sugeridos).",
    "movimento_mensal": "Para o Qlik. Responde: quantos SKUs entraram e saíram do sortimento em "
    "cada mês, e quanto isso pesou no faturamento? Dá para quebrar por departamento, grupo, "
    "subgrupo, comprador e gerente.",
    "funil_novos": "Para o Qlik. A foto de cada mês dos itens novos: quantos estão em cada "
    "situação. Cada linha já traz a explicação da etapa.",
    "vendas_mensais": "Para o Qlik. Venda, unidades e margem de cada SKU em cada mês, para "
    "desenhar o histórico do item. Liga com a aba skus pela chave_sku.",
}

COLUNAS = {
    # --- lista_para_decidir ---
    "Lista": "1-Principal: para decidir. 2-Revisar: o mercado diz que o item vende bem, vale "
    "conferir antes. 3-Outros: sugeridos, mas sem prioridade.",
    "Bandeira": "Rede Top (varejo) ou Preceiro (atacado). Cada bandeira é analisada separada.",
    "Código do produto": "Código interno do produto.",
    "Código de barras": "Código de barras (EAN) do produto.",
    "Produto": "Descrição do produto.",
    "Departamento": "Departamento do produto.",
    "Subgrupo": "Subgrupo do produto. O item só é comparado com os outros do mesmo subgrupo.",
    "Comprador": "Comprador responsável.",
    "Gerente": "Gerente responsável.",
    "Itens no subgrupo": "Quantos itens do subgrupo foram comparados.",
    "Venda R$/mês": "Venda média por mês do item (ano móvel, só meses com venda).",
    "Venda R$/mês (mediana do subgrupo)": "O item do meio do subgrupo vende isso por mês.",
    "Unid./mês": "Unidades vendidas por mês pelo item.",
    "Unid./mês (mediana do subgrupo)": "Unidades por mês do item do meio do subgrupo.",
    "Margem %": "Margem do item em % da venda.",
    "Margem % (mediana do subgrupo)": "Margem % do item do meio do subgrupo.",
    "Mercado": "O que o mercado (Nielsen) diz: 'Vende bem no mercado' = está entre os 10% que "
    "mais vendem da categoria; 'Também é fraco no mercado' = cauda da categoria; "
    "'Mercado neutro'; 'Sem dado de mercado' = o código de barras não aparece na base.",
    "Lojas ativas": "Em quantas lojas da bandeira o item está ativo.",
    "Estoque (un.)": "Unidades em estoque hoje, somando as lojas.",
    "Estoque (R$ a custo)": "Valor do estoque hoje, a custo.",
    # --- skus ---
    "chave_sku": "Liga as abas no Qlik: 'bandeira|cod_produto'.",
    "mes_referencia": "Último mês fechado usado na análise.",
    "bandeira": "Rede Top (varejo) ou Preceiro (atacado).",
    "cod_produto": "Código interno do produto.",
    "cod_barras": "Código de barras (EAN) do produto.",
    "produto": "Descrição do produto.",
    "departamento": "Departamento do produto.",
    "grupo": "Grupo do produto.",
    "subgrupo": "Subgrupo do produto. O item só é comparado com os outros do mesmo subgrupo.",
    "comprador": "Comprador responsável.",
    "gerente": "Gerente responsável.",
    "lista": "principal (para decidir), revisar (o mercado diz que vende bem), outros "
    "(sugerido sem prioridade). Vazio = não foi sugerido.",
    "quadrante": "estrela (vende bem e dá margem), nicho (vende pouco, dá margem), atencao (vende "
    "bem, margem baixa), d_list (vende pouco e margem baixa), em_maturacao, poucos_dados "
    "(ainda não analisado) ou sem_comparaveis (subgrupo com menos de 3 itens).",
    "prioridade": "Só para o quadrante d_list: 'alta' = pior quartil do subgrupo em unidades e "
    "margem ao mesmo tempo; 'normal' = demais.",
    "sinal_mercado": "confirma (também é fraco no mercado), contesta (está no top 10% da "
    "categoria no mercado), neutro, sem_dado.",
    "situacao_novo": "Só para itens que começaram a vender nos últimos 6 meses. Veja a aba "
    "funil_novos para o significado de cada situação.",
    "alerta_maturacao": "Verdadeiro = item novo ainda não analisado, mas desde que entrou está "
    "entre os 25% piores do subgrupo em unidades e margem. É um aviso, não é sugestão de D-LIST.",
    "venda_media_mes": "Venda média por mês do item em R$ (ano móvel, só meses com venda).",
    "qtde_media_mes": "Unidades vendidas por mês.",
    "margem_pct": "Margem em % da venda (0.25 = 25%).",
    "skus_no_subgrupo": "Quantos itens foram comparados no subgrupo.",
    "subgrupo_venda_mediana": "Venda por mês do item do meio do subgrupo.",
    "subgrupo_qtde_mediana": "Unidades por mês do item do meio do subgrupo.",
    "subgrupo_margem_mediana": "Margem % do item do meio do subgrupo.",
    "primeira_venda": "Mês da primeira venda do ciclo atual do item (a base não traz a data de "
    "cadastro). Volta a contar se o item ficou 6 meses sem vender.",
    "lojas_ativas": "Em quantas lojas da bandeira o item está ativo.",
    "estoque_total": "Unidades em estoque hoje, somando as lojas.",
    "valor_estoque": "Valor do estoque hoje, a custo.",
    "motivo": "Explicação em texto da classificação do item.",
    # --- movimento_mensal ---
    "mes": "Mês (primeiro dia).",
    "skus_que_entraram": "SKUs que fizeram a primeira venda neste mês.",
    "skus_que_sairam": "SKUs que ficaram 3 meses fechados sem vender (contados no mês seguinte "
    "à última venda).",
    "venda_dos_novos": "Venda do mês, em R$, dos itens que entraram nos últimos 6 meses. É "
    "bruta: não desconta o que o item novo tirou de outros itens.",
    "venda_total": "Venda total do mês em R$ (base para calcular o % dos novos).",
    "venda_mensal_perdida": "Venda mensal em R$ que os SKUs que saíram faziam (média dos 12 meses "
    "antes da saída).",
    "saida_confirmada": "Verdadeiro quando a saída do mês já pode ser contada. Nos 2 últimos "
    "meses é falso: ainda faltam meses para saber se o item voltou. Filtre por esta coluna.",
    # --- funil_novos ---
    "ordem": "Posição da etapa no funil.",
    "etapa": "Nome da etapa.",
    "o_que_significa": "Explicação da etapa.",
    "skus": "Quantos SKUs estão nessa etapa.",
    # --- vendas_mensais ---
    "mes_ref": "Mês da venda (primeiro dia).",
    "venda": "Venda do mês em R$.",
    "qtde": "Unidades vendidas no mês.",
    "margem": "Margem do mês em R$.",
    # --- comum ---
    "data_geracao": "Data em que o arquivo foi gerado.",
}


def tabela_dicionario(abas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Uma linha por aba e por coluna do arquivo, com a explicação."""
    linhas = []
    for aba, tabela in abas.items():
        linhas.append({"aba": aba, "coluna": "(aba inteira)", "o_que_e": ABAS[aba]})
        for coluna in tabela.columns:
            linhas.append({"aba": aba, "coluna": coluna,
                           "o_que_e": COLUNAS.get(coluna, "SEM EXPLICAÇÃO")})
    return pd.DataFrame(linhas)
