"""Relatórios mensais da D-LIST: um Excel por comprador e um consolidado para o diretor.

Cada Excel abre em uma aba de resumo (cartões, gráficos e os maiores estoques parados) e traz a
lista de itens para filtrar. Para cada relatório sai também o texto do e-mail (HTML) e, no fim, um
`manifest.csv` com tudo que o envio precisa (destinatário, assunto, anexo e corpo). O script **não
envia** nada: o envio é um passo à parte.

Saída: `<pasta>/AAAA-MM/`. O desenho do Excel está em `app/relatorio_excel.py`.
"""

import re
import unicodedata
from pathlib import Path

import pandas as pd

from app import config, funil
from app import relatorio_excel as excel
from app.formato import (
    brl, inteiro, percentual, periodo_interno, periodo_mercado, rotulo_mercado,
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
        "Índice de preço": d["price_index"], "% Venda em oferta": d["pct_venda_oferta"],
        "Mercado": _mercado_texto(d),
        "Faturamento do item no mercado – 52 semanas (R$)": d["mercado_valor"],
        "Lojas ativas": d["lojas_ativas"],
        "Estoque (un.)": d["estoque_total"], "Estoque (R$ a custo)": d["valor_estoque"],
    })
    return pd.DataFrame(campos).reset_index(drop=True)


def dados_comprador(carteira: pd.DataFrame) -> dict:
    """Tudo que o relatório de um comprador precisa, a partir dos itens da carteira dele."""
    lista = carteira[carteira["sugerido_dlist"]]
    analisados = int((~carteira["quadrante"].isin(NAO_ANALISADOS)).sum())
    alertas = carteira[carteira["alerta_maturacao"]]
    top = lista.nlargest(TOP_ITENS, "valor_estoque")
    return {
        "lista": lista, "alertas": alertas, "tabela_itens": tabela_itens(lista),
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

def _html_cartao(texto: str, rotulo: str, cor: str) -> str:
    return (f'<td style="background:#F3F7FB;border:1px solid #DCE6F0;border-left:5px solid {cor};'
            f'padding:12px 16px;text-align:center"><div style="font-size:22px;font-weight:bold;'
            f'color:{cor}">{texto}</div><div style="font-size:12px;color:#627284">{rotulo}'
            "</div></td>")


def _html_top(lista: pd.DataFrame, com_comprador: bool) -> str:
    if lista.empty:
        return '<p style="color:#627284">Nenhum item sugerido neste mês.</p>'
    linhas = ""
    for r in lista.nlargest(5, "valor_estoque").itertuples():
        quem = f" · {r.comprador}" if com_comprador else ""
        linhas += (
            '<tr><td style="padding:6px 10px;border-bottom:1px solid #DCE6F0">'
            f'{r.produto}<br><span style="color:#627284;font-size:12px">{r.subgrupo}{quem}</span>'
            '</td><td style="padding:6px 10px;border-bottom:1px solid #DCE6F0;text-align:right">'
            f"{brl(r.valor_estoque)}</td></tr>")
    return ('<h3 style="color:#0B3C5D;margin:22px 0 6px">Maiores estoques parados</h3>'
            f'<table style="border-collapse:collapse;width:100%;font-size:14px">{linhas}</table>')


def corpo_email(dados: dict, contexto: dict, saudacao: str, anexo: str,
                diretoria: bool = False) -> str:
    """O texto do e-mail, em HTML simples: cartões, maiores estoques e o aviso do anexo."""
    cartoes = "".join([
        _html_cartao(dados["itens_txt"], "itens sugeridos", "#0082C8"),
        _html_cartao(dados["estoque_txt"], "estoque parado a custo", "#D5161D"),
        _html_cartao(dados["venda_txt"], "venda no ano móvel", "#F9B000"),
    ])
    alerta = ""
    if dados["n_alertas"]:
        alerta = (f'<p style="color:#627284">Atenção: {dados["n_alertas"]} item(ns) novo(s) em '
                  "alerta de maturação (detalhes no anexo).</p>")
    return (
        '<html><body style="font-family:Calibri,Arial,sans-serif;color:#202A36;max-width:680px">'
        '<div style="background:#0B3C5D;color:#fff;padding:16px 20px;font-size:20px;'
        'font-weight:bold">D-LIST · Relatório mensal</div>'
        f'<div style="background:#0082C8;color:#fff;padding:6px 20px;font-size:13px">'
        f'{contexto["escopo"]} · Ano móvel: {contexto["periodo"]["ano_movel"]}</div>'
        f'<p style="margin:18px 0 12px">{saudacao}</p>'
        "<p>Segue a sugestão de D-LIST deste mês. O sistema <b>sugere</b>; a decisão é de uma "
        "pessoa.</p>"
        f'<table style="border-spacing:8px;width:100%"><tr>{cartoes}</tr></table>'
        f'<p style="color:#202A36;margin:4px 0 0">{funil.resumo_em_frase(dados["funil"])}</p>'
        f"{_html_top(dados['lista'], diretoria)}{alerta}"
        "<p style=\"margin-top:22px\">A lista completa, com os gráficos e o comparativo com o "
        f"subgrupo, está no anexo <b>{anexo}</b>.</p>"
        f'<p style="color:#627284;font-size:12px">Gerado em {contexto["geracao"]:%d/%m/%Y}. Itens '
        "com menos de 90 dias de venda não são analisados.</p></body></html>")


# ------------------------------------------------------------------ geração

def _itens(n: int) -> str:
    """'1 item sugerido', '0 itens sugeridos', '5 itens sugeridos'."""
    return f"{n} item sugerido" if n == 1 else f"{n} itens sugeridos"


def _limpar_nome(texto: str) -> str:
    """Nome seguro para arquivo: sem acento e sem caracteres proibidos."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    limpo = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 .,()&-]+", " ", texto)).strip()
    return limpo.rstrip(". ")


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
    return {"nome": nome, "escopo": escopo, "periodo": periodo, "mercado": mercado,
            "geracao": geracao, "subtitulo": subtitulo}


def gravar_comprador(nome: str, carteira: pd.DataFrame, pasta: Path,
                     geracao: pd.Timestamp) -> dict:
    """O Excel e o e-mail de um comprador. Devolve os dados para o manifest."""
    dados = dados_comprador(carteira)
    contexto = _contexto(carteira, f"Comprador: {nome}", geracao, nome)
    arquivo = pasta / f"D-LIST {geracao:%Y-%m} - Comprador - {_limpar_nome(nome)}.xlsx"
    excel.escrever_comprador(arquivo, dados, contexto)
    corpo = arquivo.with_suffix(".html")
    corpo.write_text(corpo_email(dados, contexto, f"Olá, {nome.split()[0]}!", arquivo.name),
                     encoding="utf-8")
    return {"tipo": "comprador", "destinatario": nome, "arquivo": arquivo, "corpo": corpo,
            "assunto": f"D-LIST {geracao:%m/%Y}: {_itens(dados['itens'])} na sua carteira",
            "itens": dados["itens"], "estoque": dados["estoque"]}


def gravar_diretor(resultado: pd.DataFrame, pasta: Path, geracao: pd.Timestamp,
                   previo: pd.DataFrame | None = None) -> dict:
    """O consolidado da diretoria: resumo, por comprador, por departamento e todos os itens."""
    dados = dados_diretor(resultado, previo)
    contexto = _contexto(resultado, "Rede Top e Preceiro", geracao)
    arquivo = pasta / f"D-LIST {geracao:%Y-%m} - Diretoria.xlsx"
    excel.escrever_diretor(arquivo, dados, contexto)
    contexto["escopo"] = "Visão da diretoria (Rede Top e Preceiro)"
    corpo = arquivo.with_suffix(".html")
    corpo.write_text(corpo_email(dados, contexto, "Olá!", arquivo.name, diretoria=True),
                     encoding="utf-8")
    return {"tipo": "diretoria", "destinatario": "Diretoria", "arquivo": arquivo, "corpo": corpo,
            "assunto": f"D-LIST {geracao:%m/%Y}: visão da diretoria ({_itens(dados['itens'])})",
            "itens": dados["itens"], "estoque": dados["estoque"]}


def gerar_todos(resultado: pd.DataFrame, pasta: Path | None = None,
                geracao: pd.Timestamp | None = None, contatos: Path | None = None,
                previo: pd.DataFrame | None = None) -> Path:
    """Gera o relatório de cada comprador, o da diretoria e o `manifest.csv`. Devolve a pasta."""
    geracao = pd.Timestamp(geracao or pd.Timestamp.today()).normalize()
    pasta = Path(pasta or config.RELATORIOS_DIR) / f"{geracao:%Y-%m}"
    pasta.mkdir(parents=True, exist_ok=True)
    emails = ler_contatos(contatos if contatos is not None else config.CONTATOS_PATH)
    if previo is None and config.FUNIL_PREVIO_PATH.exists():
        previo = pd.read_parquet(config.FUNIL_PREVIO_PATH)

    relatorios = [
        gravar_comprador(nome, resultado[resultado["comprador"] == nome], pasta, geracao)
        for nome in sorted(resultado["comprador"].dropna().unique(), key=str)
        if nome != SEM_COMPRADOR
    ]
    relatorios.append(gravar_diretor(resultado, pasta, geracao, previo))

    manifest = pd.DataFrame([{
        "tipo": r["tipo"], "destinatario": r["destinatario"],
        "email": emails.get(str(r["destinatario"]).strip().lower(), ""),
        "assunto": r["assunto"], "anexo": r["arquivo"].name, "corpo_html": r["corpo"].name,
        "itens_sugeridos": r["itens"], "estoque_parado": round(r["estoque"], 2),
    } for r in relatorios])
    manifest.to_csv(pasta / "manifest.csv", index=False, sep=";", encoding="utf-8-sig")
    return pasta
