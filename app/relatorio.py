"""Relatórios mensais da D-LIST: um Excel por comprador e um consolidado para o diretor.

Cada Excel abre em uma aba de resumo (cartões, gráficos e os maiores estoques parados) e traz a
lista de itens para filtrar. Para cada relatório sai também o texto do e-mail (HTML) e, no fim, um
`manifest.csv` com tudo que o envio precisa (destinatário, assunto, anexo e corpo). O script **não
envia** nada: o envio é um passo à parte.

Saída: `<pasta>/AAAA-MM/`. O desenho do Excel está em `app/relatorio_excel.py`.
"""

from html import escape
from pathlib import Path

import pandas as pd

from app import aprovacao as aprovacao_mod
from app import config, funil
from app import email_layout as layout
from app import relatorio_excel as excel
from app.formato import (
    brl, inteiro, nome_seguro, percentual, periodo_interno, periodo_mercado, rotulo_mercado,
)

NAO_ANALISADOS = ("em_maturacao", "sem_comparaveis")
SEM_COMPRADOR = "Sem informação"
TOP_ITENS = 8  # itens em "maiores estoques parados" no Excel
TOP_GRAFICO = 10  # barras nos gráficos por comprador e por departamento
ORDEM_MERCADO = [
    "Boa performance no mercado", "Performance razoável no mercado",
    "Baixa performance no mercado", "Sem dado de mercado",
]


# ------------------------------------------------------------------ os números

def _por(lista: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Itens, estoque e venda da lista, agrupados por `coluna`, do maior estoque ao menor."""
    agrupado = lista.groupby(coluna).agg(
        itens=("chave_sku", "size"), estoque=("valor_estoque", "sum"), venda=("venda", "sum")
    )
    return agrupado.sort_values("estoque", ascending=False).reset_index()


def _por_mercado(lista: pd.DataFrame) -> pd.DataFrame:
    contagem = lista["performance_mercado"].value_counts()
    return pd.DataFrame({"mercado": ORDEM_MERCADO,
                         "itens": [int(contagem.get(m, 0)) for m in ORDEM_MERCADO]})


def _mercado_texto(tabela: pd.DataFrame) -> list:
    return [rotulo_mercado(p, c)
            for p, c in zip(tabela["performance_mercado"], tabela["mercado_curva"])]


def _mercado_curto(tabela: pd.DataFrame) -> list:
    """'Boa · Curva A': a versão curta, para caber no resumo."""
    curtos = {"Boa performance no mercado": "Boa", "Performance razoável no mercado": "Razoável",
              "Baixa performance no mercado": "Baixa"}
    return [f"{curtos[p]} · Curva {c}" if p in curtos else "Sem dado"
            for p, c in zip(tabela["performance_mercado"], tabela["mercado_curva"])]


def tabela_itens(lista: pd.DataFrame, com_responsavel: bool = False) -> pd.DataFrame:
    """A lista de D-LIST em português, do maior estoque parado ao menor."""
    d = lista.sort_values("valor_estoque", ascending=False)
    campos = {"Bandeira": d["bandeira"]}
    if com_responsavel:
        campos["Comprador"], campos["Gerente"] = d["comprador"], d["gerente"]
    posicao = [f"{int(p)} de {int(n)}"
               for p, n in zip(d["posicao_venda_subgrupo"], d["skus_no_subgrupo"])]
    campos.update({
        "Departamento": d["departamento"], "Subgrupo": d["subgrupo"], "Código": d["cod_produto"],
        "Produto": d["produto"], "Posição no subgrupo": posicao,
        "Decil": d["decil_venda_subgrupo"], "Curva ABC": d["curva"],
        "Venda mediana/mês (R$)": d["venda_mediana_mes"],
        "Venda mediana/mês do subgrupo (R$)": d["subgrupo_venda_mediana_mes"],
        "Unid. mediana/mês": d["qtde_mediana_mes"],
        "Unid. mediana/mês do subgrupo": d["subgrupo_qtde_mediana_mes"],
        "Margem % (ano móvel)": d["margem_pct"], "Margem % do subgrupo": d["subgrupo_margem_pct"],
        "PMV nosso (R$)": d["pmv"], "PMV mercado (R$)": d["mercado_preco_medio"],
        "Índice de preço": d["price_index"], "% Venda em oferta (nosso)": d["pct_venda_oferta"],
        "% Venda em oferta (mercado)": d.get("mercado_pct_oferta", float("nan")),
        "Mercado": _mercado_texto(d),
        "Faturamento do item no mercado – 52 semanas (R$)": d["mercado_valor"],
        "Lojas ativas": d["lojas_ativas"],
        "Estoque (un.)": d["estoque_total"], "Estoque (R$ a custo)": d["valor_estoque"],
    })
    return pd.DataFrame(campos).reset_index(drop=True)


def _em_bloqueio(carteira: pd.DataFrame) -> pd.DataFrame:
    """Itens já aprovados (comprador e gerente) que ainda estão ativos em alguma loja."""
    if "em_bloqueio" not in carteira:
        return carteira.iloc[0:0]
    return carteira[carteira["em_bloqueio"]]


def tabela_bloqueio(em_bloqueio: pd.DataFrame) -> pd.DataFrame:
    """Os itens aprovados que ainda não foram bloqueados em todas as lojas, com as lojas que já
    não têm estoque (essas precisam ser bloqueadas agora) no topo."""
    d = em_bloqueio.assign(
        sem_estoque=em_bloqueio.get("lojas_ativas_sem_estoque", 0)
    ).sort_values(["sem_estoque", "valor_estoque"], ascending=False)
    aprovado_em = [f"{m[5:7]}/{m[:4]}" if m else "" for m in d.get("aprovado_em", [])]
    return pd.DataFrame({
        "Bandeira": d["bandeira"], "Departamento": d["departamento"], "Subgrupo": d["subgrupo"],
        "Código": d["cod_produto"], "Produto": d["produto"], "Aprovado em": aprovado_em,
        "Lojas ativas (falta bloquear)": d["lojas_ativas"],
        "Ativas sem estoque: bloquear agora": d["sem_estoque"],
        "Estoque (un.)": d["estoque_total"], "Estoque (R$ a custo)": d["valor_estoque"],
    }).reset_index(drop=True)


def dados_comprador(carteira: pd.DataFrame) -> dict:
    """Tudo que o relatório de um comprador precisa, a partir dos itens da carteira dele."""
    lista = carteira[carteira["sugerido_dlist"]]
    analisados = int((~carteira["quadrante"].isin(NAO_ANALISADOS)).sum())
    alertas = carteira[carteira["alerta_maturacao"]]
    top = lista.nlargest(TOP_ITENS, "valor_estoque")
    bloqueio = tabela_bloqueio(_em_bloqueio(carteira))
    return {
        "lista": lista, "alertas": alertas, "tabela_itens": tabela_itens(lista),
        "tabela_bloqueio": bloqueio, "n_bloqueio": len(bloqueio),
        "lojas_bloquear_agora": int(bloqueio["Ativas sem estoque: bloquear agora"].sum()),
        "funil": funil.contagens(carteira), "funil_tabela": funil.tabela(funil.contagens(carteira)),
        "itens": len(lista), "estoque": float(lista["valor_estoque"].sum()),
        "venda": float(lista["venda"].sum()), "analisados": analisados,
        "n_alertas": len(alertas),
        "itens_txt": inteiro(len(lista)), "estoque_txt": brl(lista["valor_estoque"].sum()),
        "venda_txt": brl(lista["venda"].sum()), "analisados_txt": inteiro(analisados),
        "pct_txt": percentual(len(lista) / analisados if analisados else 0.0),
        "bandeiras": _por(lista, "bandeira"),
        "departamentos": _por(lista, "departamento").head(TOP_GRAFICO),
        "mercado": _por_mercado(lista),
        "top": top.assign(mercado_texto=_mercado_curto(top)),
    }


def _tabela_por(resultado: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Uma linha por valor de `coluna` (inclusive quem não tem item sugerido)."""
    todos = pd.DataFrame({"chave": sorted(resultado[coluna].dropna().unique(), key=str)})
    sugeridos = _por(resultado[resultado["sugerido_dlist"]], coluna)
    sugeridos = sugeridos.rename(columns={coluna: "chave"})
    analisados = resultado[~resultado["quadrante"].isin(NAO_ANALISADOS)].groupby(coluna).size()
    alertas = resultado[resultado["alerta_maturacao"]].groupby(coluna).size()
    tabela = todos.merge(sugeridos, on="chave", how="left").fillna(
        {"itens": 0, "estoque": 0.0, "venda": 0.0})
    tabela["analisados"] = tabela["chave"].map(analisados).fillna(0).astype(int)
    tabela["pct"] = tabela["itens"] / tabela["analisados"].where(tabela["analisados"] > 0)
    tabela["alertas"] = tabela["chave"].map(alertas).fillna(0).astype(int)
    return tabela.sort_values(["estoque", "chave"], ascending=[False, True]).reset_index(drop=True)


def dados_diretor(resultado: pd.DataFrame, previo: pd.DataFrame | None = None) -> dict:
    """Tudo que o consolidado da diretoria precisa, a partir de todos os itens."""
    lista = resultado[resultado["sugerido_dlist"]]
    compradores = _por(lista, "comprador")
    return {
        "lista": lista, "alertas": resultado[resultado["alerta_maturacao"]],
        "tabela_itens": tabela_itens(lista, com_responsavel=True),
        "funil": funil.contagens(resultado), "funil_bandeiras": funil.por_bandeira(resultado),
        "funil_tabela": funil.tabela(funil.contagens(resultado)),
        "funil_previo": funil.tabela_previa(previo) if previo is not None else None,
        "itens": len(lista), "estoque": float(lista["valor_estoque"].sum()),
        "venda": float(lista["venda"].sum()), "n_alertas": int(resultado["alerta_maturacao"].sum()),
        "itens_txt": inteiro(len(lista)), "estoque_txt": brl(lista["valor_estoque"].sum()),
        "venda_txt": brl(lista["venda"].sum()), "compradores_txt": inteiro(len(compradores)),
        "bandeiras": _por(lista, "bandeira"), "mercado": _por_mercado(lista),
        "compradores_top": compradores.head(TOP_GRAFICO),
        "por_comprador": _tabela_por(resultado, "comprador"),
        "por_departamento": _tabela_por(resultado, "departamento"),
    }


# ------------------------------------------------------------------ e-mail

def _html_top(lista: pd.DataFrame, com_comprador: bool) -> str:
    if lista.empty:
        return layout.paragrafo("Nenhum item sugerido neste mês.", layout.MUTED)
    linhas = []
    for r in lista.nlargest(5, "valor_estoque").itertuples():
        quem = f" · {escape(str(r.comprador))}" if com_comprador else ""
        linhas.append([
            f'{escape(str(r.produto))}<br><span style="color:{layout.MUTED};font-size:11px">'
            f"{escape(str(r.subgrupo))}{quem}</span>", brl(r.valor_estoque)])
    return (layout.titulo_secao("Maiores estoques parados")
            + layout.tabela(["Produto", "Estoque a custo"], linhas))


def corpo_email(dados: dict, contexto: dict, saudacao: str, anexo: str,
                diretoria: bool = False, aprovacao: str | None = None) -> str:
    """O texto do e-mail no padrão do grupo: cartões, maiores estoques e o aviso do anexo. Com
    `aprovacao` (nome da planilha), pede a decisão do comprador."""
    cartoes = layout.cartoes([
        (dados["itens_txt"], "itens sugeridos", layout.AZUL),
        (dados["estoque_txt"], "estoque parado a custo", layout.NEG),
        (dados["venda_txt"], "venda no ano móvel", layout.AMBAR),
    ])
    alerta = ""
    if dados["n_alertas"]:
        alerta = layout.destaque(f'Atenção: {dados["n_alertas"]} item(ns) novo(s) em alerta de '
                                 "maturação (detalhes no anexo).")
    bloqueio = ""
    if dados.get("n_bloqueio"):
        bloqueio = layout.destaque(
            f"<b>{dados['n_bloqueio']} item(ns) já aprovados</b> ainda não foram bloqueados em "
            "todas as lojas e <b>não entram</b> na contagem de novos itens. Item aprovado precisa "
            "ser bloqueado em todas as lojas"
            + (f": <b>{dados['lojas_bloquear_agora']} loja(s)</b> já estão ativas e sem estoque "
               "e devem ser bloqueadas agora" if dados["lojas_bloquear_agora"] else "")
            + ". Veja a aba <b>Em bloqueio</b> do anexo.", layout.NEG)
    pedido = ""
    if aprovacao:
        pedido = layout.destaque(
            f"<b>O que fazer:</b> abra a planilha <b>{escape(aprovacao)}</b> (pasta Aprovacao, "
            "no compartilhamento da área comercial) e marque <b>Aprovar</b> ou "
            "<b>Rejeitar</b> em cada item. Só entra na D-LIST o item que você e o gerente "
            "aprovarem.", layout.AZUL)
    corpo = "".join([
        layout.paragrafo(saudacao),
        layout.paragrafo("Segue a sugestão de D-LIST deste mês. O sistema <b>sugere</b>; a "
                         "decisão é de uma pessoa."),
        cartoes,
        layout.paragrafo(funil.resumo_em_frase(dados["funil"])),
        _html_top(dados["lista"], diretoria), alerta,
        layout.paragrafo(f"A lista completa, com os gráficos e o comparativo com o subgrupo, "
                         f"está no anexo <b>{escape(anexo)}</b>."),
        pedido, bloqueio,
    ])
    estoque = f' {contexto["estoque"]}.' if contexto.get("estoque") else ""
    rodape = (f'Gerado em {contexto["geracao"]:%d/%m/%Y}.{estoque} Itens com menos de 90 dias '
              "de venda não são analisados.")
    subtitulo = f'{escape(contexto["escopo"])} · Ano móvel: {contexto["periodo"]["ano_movel"]}'
    return layout.moldura("Relatório mensal", subtitulo, corpo, rodape)


# ------------------------------------------------------------------ geração

def _itens(n: int) -> str:
    """'1 item sugerido', '0 itens sugeridos', '5 itens sugeridos'."""
    return f"{n} item sugerido" if n == 1 else f"{n} itens sugeridos"


def ler_contatos(caminho: Path) -> dict[str, str]:
    """E-mails por nome (colunas `nome` e `email`; a diretoria entra como `Diretoria`)."""
    if not caminho.exists():
        return {}
    tabela = pd.read_csv(caminho, sep=None, engine="python", dtype=str, encoding="utf-8-sig")
    tabela.columns = [c.strip().lower() for c in tabela.columns]
    return {str(n).strip().lower(): str(e).strip()
            for n, e in zip(tabela["nome"], tabela["email"]) if pd.notna(n) and pd.notna(e)}


def _contexto(base: pd.DataFrame, escopo: str, geracao: pd.Timestamp, nome: str = "") -> dict:
    periodo = periodo_interno(pd.Timestamp(base["mes_referencia"].iloc[0]))
    textos = base["mercado_periodo"].dropna()
    mercado = periodo_mercado(textos.iloc[0]) if len(textos) else "Sem dados de mercado."
    subtitulo = f"{escopo}  ·  Ano móvel: {periodo['ano_movel']}  ·  Gerado em {geracao:%d/%m/%Y}"
    datas = base["data_estoque"].dropna() if "data_estoque" in base else []
    estoque = f"Posição de estoque de {pd.Timestamp(datas.max()):%d/%m/%Y}" if len(datas) else ""
    if estoque:
        subtitulo += f"  ·  {estoque}"
    return {"nome": nome, "escopo": escopo, "periodo": periodo, "mercado": mercado,
            "geracao": geracao, "subtitulo": subtitulo, "estoque": estoque}


def gravar_comprador(nome: str, carteira: pd.DataFrame, pasta: Path, geracao: pd.Timestamp,
                     envio: Path) -> dict:
    """O Excel (em `pasta`) e o e-mail (em `envio`) de um comprador. Devolve os do manifest."""
    dados = dados_comprador(carteira)
    contexto = _contexto(carteira, f"Comprador: {nome}", geracao, nome)
    arquivo = pasta / f"D-LIST {geracao:%Y-%m} - Comprador - {nome_seguro(nome)}.xlsx"
    excel.escrever_comprador(arquivo, dados, contexto)
    corpo = envio / arquivo.with_suffix(".html").name
    aprovacao = aprovacao_mod.nome_do_arquivo(geracao, nome)
    corpo.write_text(corpo_email(dados, contexto, f"Olá, {nome.split()[0]}!", arquivo.name,
                                 aprovacao=aprovacao), encoding="utf-8")
    return {"tipo": "comprador", "destinatario": nome, "arquivo": arquivo, "corpo": corpo,
            "aprovacao": aprovacao,
            "assunto": f"D-LIST {geracao:%m/%Y}: {_itens(dados['itens'])} na sua carteira",
            "itens": dados["itens"], "estoque": dados["estoque"]}


def gravar_diretor(resultado: pd.DataFrame, pasta: Path, geracao: pd.Timestamp, envio: Path,
                   previo: pd.DataFrame | None = None) -> dict:
    """O consolidado da diretoria: resumo, por comprador, por departamento e todos os itens."""
    dados = dados_diretor(resultado, previo)
    contexto = _contexto(resultado, "Rede Top e Preceiro", geracao)
    arquivo = pasta / f"D-LIST {geracao:%Y-%m} - Diretoria.xlsx"
    excel.escrever_diretor(arquivo, dados, contexto)
    contexto["escopo"] = "Visão da diretoria (Rede Top e Preceiro)"
    corpo = envio / arquivo.with_suffix(".html").name
    corpo.write_text(corpo_email(dados, contexto, "Olá!", arquivo.name, diretoria=True),
                     encoding="utf-8")
    return {"tipo": "diretoria", "destinatario": "Diretoria", "arquivo": arquivo, "corpo": corpo,
            "assunto": f"D-LIST {geracao:%m/%Y}: visão da diretoria ({_itens(dados['itens'])})",
            "itens": dados["itens"], "estoque": dados["estoque"]}


def gerar_todos(resultado: pd.DataFrame, pasta: Path | None = None,
                geracao: pd.Timestamp | None = None, contatos: Path | None = None,
                previo: pd.DataFrame | None = None, envio: Path | None = None) -> Path:
    """Gera o Excel de cada comprador e o da diretoria em `pasta` (a que o time comercial vê).
    Os e-mails em HTML e o `manifest.csv`, que são só do n8n, vão para `envio`.
    Devolve a pasta dos Excel."""
    geracao = pd.Timestamp(geracao or pd.Timestamp.today()).normalize()
    pasta = Path(pasta or config.RELATORIOS_DIR) / f"{geracao:%Y-%m}"
    envio = Path(envio or config.ENVIO_DIR) / f"{geracao:%Y-%m}"
    pasta.mkdir(parents=True, exist_ok=True)
    envio.mkdir(parents=True, exist_ok=True)
    emails = ler_contatos(contatos if contatos is not None else config.CONTATOS_PATH)
    if previo is None and config.FUNIL_PREVIO_PATH.exists():
        previo = pd.read_parquet(config.FUNIL_PREVIO_PATH)

    sugeridos = resultado[resultado["sugerido_dlist"]]
    relatorios = [  # quem não tem item sugerido não recebe relatório nem e-mail
        gravar_comprador(nome, resultado[resultado["comprador"] == nome], pasta, geracao, envio)
        for nome in sorted(sugeridos["comprador"].dropna().unique(), key=str)
        if nome != SEM_COMPRADOR
    ]
    relatorios.append(gravar_diretor(resultado, pasta, geracao, envio, previo))

    manifest = pd.DataFrame([{
        "tipo": r["tipo"], "destinatario": r["destinatario"],
        "email": emails.get(str(r["destinatario"]).strip().lower(), ""),
        "assunto": r["assunto"], "anexo": r["arquivo"].name, "corpo_html": r["corpo"].name,
        "planilha_aprovacao": r.get("aprovacao", ""), "mes": f"{geracao:%Y-%m}",
        "itens_sugeridos": r["itens"], "estoque_parado": round(r["estoque"], 2),
    } for r in relatorios])
    manifest.to_csv(envio / "manifest.csv", index=False, sep=";", encoding="utf-8-sig")
    return pasta
