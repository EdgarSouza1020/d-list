"""Padronizacao da base mensal de vendas (uma linha por mes, bandeira e SKU)."""

import re
import unicodedata

import pandas as pd

MESES = {
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
}

# Códigos de barras que não são EAN de produto: 2 = peso/preço variável (GS1), 9000 = balança
PREFIXOS_PESAVEIS = ("2", "9000")

# Código de barras real tem 8 dígitos ou mais (EAN-8, UPC, EAN-13). O Excel guarda o código
# como número e perde o zero à esquerda, então 8 a 13 dígitos cobre todos. Os códigos com 7
# dígitos ou menos são internos (balança, padaria, hortifrúti) e nunca aparecem no mercado.
MIN_BARCODE_LEN = 8

# Departamentos analisados mesmo com código interno ou venda fracionada (decisão do negócio),
# exceto o vale gás, que é serviço e não produto. E códigos de barras avaliados caso a caso.
DEPARTAMENTOS_MANTIDOS = ("mercearia doce", "bazar")
PRODUTO_IGNORADO = "vale gas"
# Departamentos fora do escopo da D-LIST (decisão do negócio): saem logo no início.
DEPARTAMENTOS_EXCLUIDOS = ("acougue", "flv", "almoxarifado")
# Compradores fora do escopo (decisão do negócio): os itens deles não entram na análise nem recebem
# relatório ou planilha de aprovação. Nomes como na base, sem acento e em minúsculas.
COMPRADORES_EXCLUIDOS = ("flavio h. m. oliveira - inf sabor", "gabriel arthur - pad. ind.",
                         "sonemar lotti")
BARRAS_MANTIDAS = frozenset({"4918455"})

# Nome padronizado (ja sem acento e sem simbolos) -> nome final usado no projeto
SEM_INFORMACAO = "Sem informação"
RENAME = {
    "gerente_comercial_comprador": "gerente",
    "gerente_comercial_departamento": "gerente",
    "sub_grupo": "subgrupo",
    "qtde_venda": "qtde",
    "venda_r": "venda",
    "venda_r_oferta": "venda_oferta",
    "margem_r": "margem",
}


def slugify(coluna: str) -> str:
    """'Cód. Produto' vira 'cod_produto'; 'Venda R$' vira 'venda_r'."""
    sem_acento = unicodedata.normalize("NFKD", coluna).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sem_acento.lower()).strip("_")


def normalize_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Padroniza nomes de colunas, converte 'Ano' + 'Mês' em data (mes_ref) e deixa os
    códigos de produto e de barras como texto."""
    df = df.copy()
    # Colunas de percentual da base ("% Venda Oferta") são descartadas: o percentual do período é
    # recalculado somando as vendas (média de percentuais mensais não representa o período).
    df = df.drop(columns=[c for c in df.columns if str(c).strip().startswith("%")])
    slugs = [slugify(coluna) for coluna in df.columns]
    df.columns = [RENAME.get(slug, slug) for slug in slugs]
    # O PMV (venda / qtde) é recalculado quando preciso, então a coluna da base é descartada
    df = df.drop(columns=[c for c in df.columns if c.startswith("pmv")])

    for responsavel in ("gerente", "comprador"):
        if responsavel in df.columns:
            nome = df[responsavel].astype("string").str.strip()
            df[responsavel] = nome.where(nome.notna() & ~nome.isin(["", "-"]), SEM_INFORMACAO)

    texto_mes = df["mes"].astype(str).str.strip().str.lower()
    numero = pd.to_numeric(texto_mes, errors="coerce")  # o parquet pode trazer o mês como 1..12
    meses = texto_mes.map(MESES).fillna(numero.where(numero.between(1, 12)))
    if meses.isna().any():
        desconhecidos = sorted(df.loc[meses.isna(), "mes"].astype(str).unique())
        raise ValueError(f"Mês desconhecido: {desconhecidos}")

    df["mes_ref"] = pd.to_datetime(
        pd.DataFrame({"year": df["ano"], "month": meses.astype(int), "day": 1})
    )
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    df["cod_barras"] = barcode_key(df["cod_barras"])
    return df.drop(columns=["ano", "mes"])


def barcode_key(barcodes: pd.Series) -> pd.Series:
    """Texto sem espaços e sem zeros à esquerda, para cruzar bases com formatos diferentes:
    '0000037804893' e 37804893 viram '37804893'."""
    return barcodes.astype(str).str.strip().str.lstrip("0")


def weighable_products(sales: pd.DataFrame) -> set[str]:
    """Produtos pesáveis, identificados por heurística: venda fracionada em algum mês, ou
    código de barras interno de balança. O ideal é trocar por um flag do cadastro."""
    fracionado = (sales["qtde"] - sales["qtde"].round()).abs() > 1e-6
    interno = sales["cod_barras"].str.startswith(PREFIXOS_PESAVEIS)
    return set(sales.loc[fracionado | interno, "cod_produto"])


def _sem_acento(texto: pd.Series) -> pd.Series:
    return (
        texto.astype(str).str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii")
        .str.lower().str.strip()
    )


def remove_excluded_departments(sales: pd.DataFrame) -> pd.DataFrame:
    """Tira os departamentos fora do escopo (Açougue, FLV, Almoxarifado), antes das outras."""
    fora = _sem_acento(sales["departamento"]).isin(DEPARTAMENTOS_EXCLUIDOS)
    return sales[~fora].reset_index(drop=True)


def is_excluded_buyer(compradores: pd.Series) -> pd.Series:
    """True para quem está na lista de compradores fora do escopo (sem diferenciar acento)."""
    return _sem_acento(compradores).isin(COMPRADORES_EXCLUIDOS)


def remove_excluded_buyers(sales: pd.DataFrame) -> pd.DataFrame:
    """Tira os itens dos compradores fora do escopo, antes de qualquer outra regra."""
    return sales[~is_excluded_buyer(sales["comprador"])].reset_index(drop=True)


def forced_keep(sales: pd.DataFrame) -> pd.Series:
    """Linhas que ficam na análise por decisão do negócio, mesmo sem código de barras real."""
    departamento = _sem_acento(sales["departamento"]).isin(DEPARTAMENTOS_MANTIDOS)
    vale = _sem_acento(sales["produto"]).str.contains(PRODUTO_IGNORADO, regex=False)
    return (departamento & ~vale) | sales["cod_barras"].isin(BARRAS_MANTIDAS)


def filter_eligible(sales: pd.DataFrame) -> pd.DataFrame:
    """Mantém os SKUs com código de barras real (8 dígitos ou mais) e que não são pesáveis,
    mais as exceções do negócio (ver `forced_keep`)."""
    tem_codigo = sales["cod_barras"].str.len() >= MIN_BARCODE_LEN
    pesavel = sales["cod_produto"].isin(weighable_products(sales))
    return sales[(tem_codigo & ~pesavel) | forced_keep(sales)].reset_index(drop=True)


def check_sales_are_current(sales: pd.DataFrame, as_of: pd.Timestamp) -> None:
    """Para a análise, com mensagem clara, se as vendas não chegam ao último mês fechado.
    Com a base atrasada, o mês mais recente ficaria de fora e distorceria todas as métricas."""
    ultimo_fechado = pd.Timestamp(as_of).normalize().replace(day=1) - pd.DateOffset(months=1)
    ultimo = sales["mes_ref"].max()
    if ultimo < ultimo_fechado:
        raise SystemExit(
            f"As vendas vão só até {ultimo:%m/%Y}, mas o último mês fechado é "
            f"{ultimo_fechado:%m/%Y}. Atualize o arquivo de vendas do gestor antes de rodar."
        )

def keep_closed_months(sales: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Remove o mês em andamento (o de `as_of`) e qualquer mês futuro: estão incompletos."""
    primeiro_dia_do_mes = pd.Timestamp(as_of).normalize().replace(day=1)
    return sales[sales["mes_ref"] < primeiro_dia_do_mes].reset_index(drop=True)


def excluded_products(sales: pd.DataFrame) -> pd.DataFrame:
    """Um SKU por linha, com o motivo da exclusão, para conferir se ficou algo importante de
    fora. Os de maior venda aparecem primeiro."""
    pesaveis_fracionado = (sales["qtde"] - sales["qtde"].round()).abs() > 1e-6
    pesaveis_codigo = sales["cod_barras"].str.startswith(PREFIXOS_PESAVEIS)
    mantido = forced_keep(sales)
    motivos = pd.DataFrame(
        {
            "cod_produto": sales["cod_produto"],
            "codigo interno (menos de 8 dígitos)": sales["cod_barras"].str.len() < MIN_BARCODE_LEN,
            "pesável: venda fracionada": pesaveis_fracionado,
            "pesável: código de balança": pesaveis_codigo,
        }
    )
    motivos.loc[mantido, motivos.columns[1:]] = False
    motivos = motivos.groupby("cod_produto").any()

    por_produto = sales.sort_values("mes_ref").groupby("cod_produto").agg(
        cod_barras=("cod_barras", "last"),
        produto=("produto", "last"),
        departamento=("departamento", "last"),
        grupo=("grupo", "last"),
        subgrupo=("subgrupo", "last"),
        venda_total=("venda", "sum"),
        primeira_venda=("mes_ref", "min"),
        ultima_venda=("mes_ref", "max"),
    )
    por_produto["motivo"] = motivos.apply(lambda linha: "; ".join(linha.index[linha]), axis=1)
    excluidos = por_produto[por_produto["motivo"] != ""]
    return excluidos.sort_values("venda_total", ascending=False).reset_index()
