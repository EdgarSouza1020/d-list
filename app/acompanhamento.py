"""Acompanhamento diário do estoque dos itens aprovados para a D-LIST, por loja.

Para cada item aprovado (comprador e gerente), mostra em cada loja da bandeira se ele está ativo ou
bloqueado e quanto estoque sobra. Lê o mesmo parquet de estoque do gestor (atualizado todo dia).
"""

import pandas as pd

from app import config
from app.data_io import gravar_parquet
from app.formato import brl, inteiro, percentual
from app.stock import ATIVO, _com_bandeira

# Item aprovado para a D-LIST: o comprador precisa bloquear em TODAS as lojas. Loja ativa sem
# estoque não tem desculpa (bloquear agora); loja com estoque pode terminar de vender.
BLOQUEAR_AGORA = "Ativo sem estoque: bloquear agora"
FALTA_BLOQUEAR = "Ativo com estoque: falta bloquear"
BLOQUEADO_COM_ESTOQUE = "Bloqueado com estoque"
ENCERRADO = "Bloqueado sem estoque"
SITUACOES = (BLOQUEAR_AGORA, FALTA_BLOQUEAR, BLOQUEADO_COM_ESTOQUE, ENCERRADO)
CHAVE_LOJA = ["bandeira", "cod_produto", "loja"]
DIAS_SEM_BAIXA = 7  # estoque que não baixa há tanto tempo é sinal de dificuldade de escoar


def _situacao(status: str, estoque: float) -> str:
    if status.strip() == ATIVO:
        return BLOQUEAR_AGORA if estoque <= 0 else FALTA_BLOQUEAR
    return BLOQUEADO_COM_ESTOQUE if estoque > 0 else ENCERRADO


def por_loja(aprovados: pd.DataFrame, estoque: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por item aprovado e loja da bandeira dele, com o status e o estoque do dia."""
    lojas = _com_bandeira(estoque).rename(columns={"idunidade": "loja"})
    itens = aprovados[["bandeira", "cod_produto", "produto", "subgrupo", "comprador", "gerente",
                       "mes_lista"]]
    t = itens.merge(lojas[["bandeira", "cod_produto", "loja", "data", "status", "estoque",
                           "custo_estoque"]], on=["bandeira", "cod_produto"], how="inner")
    t["estoque"] = t["estoque"].fillna(0.0)
    t["valor"] = t["estoque"].clip(lower=0) * t["custo_estoque"].fillna(0.0)
    t["situacao"] = [_situacao(s, e) for s, e in zip(t["status"], t["estoque"])]
    return t.sort_values(["comprador", "produto", "bandeira", "loja"]).reset_index(drop=True)


def atualizar_historico(lojas: pd.DataFrame, caminho=None) -> pd.DataFrame:
    """Guarda a foto do dia (a data vem do próprio arquivo de estoque) e devolve o histórico.
    Rodar de novo no mesmo dia substitui a foto do dia."""
    caminho = caminho or config.HISTORICO_ESTOQUE_PATH
    foto = lojas[CHAVE_LOJA + ["data", "estoque"]]
    if caminho.exists():
        antigo = pd.read_parquet(caminho)
        foto = pd.concat([antigo[~antigo["data"].isin(foto["data"].unique())], foto])
    foto = foto.sort_values("data").reset_index(drop=True)
    gravar_parquet(foto, caminho)
    return foto


def com_variacao(lojas: pd.DataFrame, historico: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta o estoque da primeira foto de cada item na loja e a variação até hoje."""
    primeira = historico.sort_values("data").drop_duplicates(CHAVE_LOJA).rename(
        columns={"estoque": "estoque_inicial", "data": "data_inicial"})
    t = lojas.merge(primeira[CHAVE_LOJA + ["estoque_inicial", "data_inicial"]], on=CHAVE_LOJA,
                    how="left")
    t["estoque_inicial"] = t["estoque_inicial"].fillna(t["estoque"])
    t["variacao"] = t["estoque"] - t["estoque_inicial"]
    return t


def item_concluido(lojas: pd.DataFrame) -> pd.Series:
    """True nas linhas de item já encerrado: bloqueado e sem estoque em TODAS as lojas."""
    return lojas["situacao"].eq(ENCERRADO).groupby(
        [lojas["bandeira"], lojas["cod_produto"]]).transform("all")


def por_item(lojas: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por item aprovado: em quantas lojas falta bloquear, onde sobra estoque e quanto."""
    chave = ["bandeira", "cod_produto", "produto", "subgrupo", "comprador", "gerente"]
    t = lojas.assign(
        agora=lojas["situacao"] == BLOQUEAR_AGORA,
        loja_agora=lojas["loja"].where(lojas["situacao"] == BLOQUEAR_AGORA, ""),
        falta=lojas["situacao"] == FALTA_BLOQUEAR,
        com_estoque=lojas["situacao"] == BLOQUEADO_COM_ESTOQUE,
        encerrada=lojas["situacao"] == ENCERRADO,
    )
    return t.groupby(chave, as_index=False).agg(
        lojas=("loja", "nunique"), bloquear_agora=("agora", "sum"),
        lojas_bloquear=("loja_agora", lambda s: ", ".join(sorted(x for x in s if x))),
        falta=("falta", "sum"), com_estoque=("com_estoque", "sum"),
        encerradas=("encerrada", "sum"), estoque=("estoque", "sum"), valor=("valor", "sum"),
        estoque_inicial=("estoque_inicial", "sum"), variacao=("variacao", "sum"),
    ).sort_values(["bloquear_agora", "valor"], ascending=False).reset_index(drop=True)


def resumo_por(lojas: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Totais por `coluna` (bandeira, comprador ou gerente)."""
    itens = por_item(lojas)
    return itens.groupby(coluna, as_index=False).agg(
        itens=("cod_produto", "size"), bloquear_agora=("bloquear_agora", "sum"),
        falta=("falta", "sum"), com_estoque=("com_estoque", "sum"),
        estoque=("estoque", "sum"), valor=("valor", "sum"),
    ).sort_values("valor", ascending=False).reset_index(drop=True)


def _dias(lojas: pd.DataFrame) -> pd.Series:
    """Dias desde a primeira foto de cada item na loja."""
    return (lojas["data"] - lojas["data_inicial"]).dt.days


def principais_pontos(lojas: pd.DataFrame) -> list[str]:
    """Frases curtas com o que mais importa hoje: o que bloquear, o andamento do escoamento, onde
    o estoque não baixa e onde ele está concentrado. `lojas` já vem com a variação."""
    if lojas.empty:
        return []
    total, pontos = len(lojas), []
    prontas = int((lojas["situacao"] == ENCERRADO).sum())
    pontos.append(f"Andamento: {prontas} de {total} combinações item x loja já estão bloqueadas "
                  f"e sem estoque ({percentual(prontas / total)}).")

    agora = lojas[lojas["situacao"] == BLOQUEAR_AGORA]
    if len(agora):
        por_item_agora = agora.groupby("produto").size().sort_values(ascending=False)
        pontos.append(
            f"Ação obrigatória: {inteiro(len(agora))} loja(s) estão ativas e sem estoque, em "
            f"{len(por_item_agora)} item(ns), e precisam ser bloqueadas agora. O maior caso é "
            f"{por_item_agora.index[0]} ({por_item_agora.iloc[0]} lojas).")
    ativas = lojas[lojas["situacao"] == FALTA_BLOQUEAR]
    if len(ativas):
        pontos.append(
            f"Ainda vendendo: {inteiro(len(ativas))} loja(s) ativas com estoque "
            f"({brl(ativas['valor'].sum())}). Podem terminar de vender, mas cada loja deve ser "
            "bloqueada assim que o estoque zerar.")

    inicial, atual = lojas["estoque_inicial"].sum(), lojas["estoque"].sum()
    dias = int(_dias(lojas).max())
    if dias >= 1 and inicial > 0:
        variacao = (atual - inicial) / inicial
        verbo = "baixou" if variacao <= 0 else "subiu"
        pontos.append(f"Escoamento: o estoque total {verbo} {percentual(abs(variacao))} em "
                      f"{dias} dia(s) (de {inteiro(inicial)} para {inteiro(atual)} unidades).")

    com_estoque = lojas[lojas["estoque"] > 0]
    parados = com_estoque[(com_estoque["variacao"] >= 0) & (_dias(com_estoque) >= DIAS_SEM_BAIXA)]
    if len(parados):
        piores = parados.groupby("produto").agg(lojas=("loja", "nunique"), valor=("valor", "sum")
                                                ).sort_values("valor", ascending=False).head(3)
        lista = "; ".join(f"{p} ({int(r.lojas)} loja(s), {brl(r.valor)})"
                          for p, r in piores.iterrows())
        pontos.append(f"Dificuldade para baixar: o estoque não diminuiu há {DIAS_SEM_BAIXA}+ dias "
                      f"em: {lista}.")

    restante = lojas.groupby("produto")["valor"].sum().sort_values(ascending=False)
    if len(restante) and restante.iloc[0] > 0:
        produto = restante.index[0]
        do_item = lojas[lojas["produto"] == produto].sort_values("valor", ascending=False)
        parcela = do_item["valor"].iloc[0] / restante.iloc[0]
        if parcela >= 0.5 and len(do_item) > 1:
            pontos.append(
                f"Oportunidade: o estoque restante de {produto} ({brl(restante.iloc[0])}) está "
                f"concentrado na loja {do_item['loja'].iloc[0]} ({percentual(parcela)}): vale "
                "priorizar a liquidação ou a transferência dessa loja.")
    return pontos
