"""O que o n8n precisa para enviar os e-mails: lido do `manifest.csv` (relatórios do mês) e do
`pendencias.csv` (lembretes). O script não envia nada: o n8n recebe estas listas pela API."""

import json
from html import escape

import pandas as pd

from app import acompanhamento as acomp
from app import config
from app import email_layout as layout
from app.formato import brl, inteiro
from app.sales import SEM_INFORMACAO


def _ler(caminho) -> pd.DataFrame:
    return pd.read_csv(caminho, sep=";", encoding="utf-8-sig", keep_default_na=False)


def _registros(tabela: pd.DataFrame) -> list[dict]:
    """A tabela como lista de dicionários só com tipos simples (o que vira JSON sem surpresa)."""
    return json.loads(tabela.to_json(orient="records", force_ascii=False))


def envios_do_mes(mes: str) -> list[dict]:
    """Um e-mail por linha do manifest do mês (AAAA-MM), já com o HTML do corpo."""
    pasta = config.ENVIO_DIR / mes
    envios = _registros(_ler(pasta / "manifest.csv"))
    for envio in envios:
        envio["corpo_html"] = (pasta / envio["corpo_html"]).read_text(encoding="utf-8")
    return envios


def resumo_do_mes(mes: str, envios: list[dict]) -> dict:
    """Os números para o aviso ao administrador: quantos e-mails e quem está sem endereço."""
    sem_email = [e["destinatario"] for e in envios if not str(e["email"]).strip()]
    return {
        "mes": mes, "total": len(envios), "com_email": len(envios) - len(sem_email),
        "sem_email": sem_email,
        "texto": (f"D-LIST {mes}: {len(envios)} relatórios gerados, "
                  f"{len(envios) - len(sem_email)} com e-mail."
                  + (f" Sem e-mail no contatos.csv: {', '.join(sem_email)}." if sem_email else "")),
    }


def _primeiro_nome(nome: str) -> str:
    return nome.split()[0] if nome.split() else nome


def corpo_pendencia(linha: dict) -> str:
    """O lembrete de quem ainda não respondeu a planilha de aprovação."""
    comprador = linha["tipo"] == "comprador"
    n, total = int(linha["itens_pendentes"]), int(linha["total_itens"])
    corpo = "".join([
        layout.paragrafo(f"Olá, {escape(_primeiro_nome(str(linha['destinatario'])))}!"),
        layout.paragrafo(f"Ainda faltam <b>{n}</b> de <b>{total}</b> itens da D-LIST para você "
                         "decidir. Só entra na D-LIST o item que o comprador e o gerente aprovam."),
        layout.cartoes([
            (str(n), "aguardando você", layout.AMBAR),
            (str(int(linha["aprovados"])), "aprovados", layout.POS),
            (str(int(linha["rejeitados"])), "rejeitados", layout.NEG),
        ]),
        layout.destaque(
            "<b>O que fazer:</b> abra "
            + ("a sua planilha de aprovação" if comprador else "as planilhas de aprovação")
            + " na pasta <b>Aprovacao</b> do compartilhamento da área comercial e marque "
            "<b>Aprovar</b> ou <b>Rejeitar</b> na coluna "
            + ("do comprador" if comprador else "do gerente") + ".", layout.AZUL),
    ])
    return layout.moldura("Itens aguardando a sua decisão", escape(str(linha["destinatario"])),
                          corpo, "Este lembrete sai toda segunda-feira enquanto houver itens "
                                 "pendentes.")


def pendencias() -> list[dict]:
    """Lê o `pendencias.csv` e acrescenta o HTML do lembrete de cada pessoa."""
    lista = _registros(_ler(config.ENVIO_DIR / "pendencias.csv"))
    for linha in lista:
        linha["corpo_html"] = corpo_pendencia(linha)
    return lista


# ------------------------------------------------- aviso diário: lojas para bloquear

LIMITE_ITENS_NO_AVISO = 20
ARQUIVO_AVISOS = "avisos_estoque.json"


def corpo_aviso_estoque(nome: str, lojas: pd.DataFrame) -> str:
    """O e-mail do dia para o comprador: as lojas ativas e sem estoque dos itens que ele aprovou
    para a D-LIST (bloquear agora), mais os principais pontos do acompanhamento dele."""
    itens = acomp.por_item(lojas)
    agora = itens[itens["bloquear_agora"] > 0]
    n_lojas = int(agora["bloquear_agora"].sum())
    linhas = [[f"{escape(str(r.produto))}<br><span style='color:{layout.MUTED};font-size:11px'>"
               f"{escape(str(r.cod_produto))} · {escape(str(r.bandeira))}</span>",
               escape(r.lojas_bloquear), str(int(r.bloquear_agora))]
              for r in agora.head(LIMITE_ITENS_NO_AVISO).itertuples()]
    resto = len(agora) - LIMITE_ITENS_NO_AVISO
    pontos = "".join(f'<li style="margin:4px 0">{escape(p)}</li>'
                     for p in acomp.principais_pontos(lojas))
    ativas_com_estoque = int(itens["falta"].sum())
    corpo = "".join([
        layout.paragrafo(f"Olá, {escape(_primeiro_nome(nome))}!"),
        layout.paragrafo(
            "Item aprovado para a D-LIST precisa ser <b>bloqueado em todas as lojas</b>. "
            f"Hoje <b>{inteiro(n_lojas)} loja(s)</b> estão <b>ativas e sem estoque</b>, em "
            f"<b>{len(agora)} item(ns)</b>: não há motivo para mantê-las ativas."),
        layout.cartoes([
            (inteiro(n_lojas), "lojas para bloquear agora", layout.NEG),
            (inteiro(ativas_com_estoque), "lojas ativas ainda com estoque", layout.AMBAR),
            (brl(itens["valor"].sum()), "estoque restante a custo", layout.AZUL),
        ]),
        layout.titulo_secao("Bloqueie hoje"),
        layout.tabela(["Produto", "Lojas para bloquear", "Qtde"], linhas, esquerda=2),
        layout.paragrafo(f"... e mais {resto} item(ns): veja o Excel do acompanhamento.",
                         layout.MUTED, "12px") if resto > 0 else "",
        layout.titulo_secao("Principais pontos"),
        f'<ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px;color:{layout.TEXTO};'
        f'line-height:1.5">{pontos}</ul>',
        layout.destaque(
            "O detalhe por loja, dia a dia, está na pasta <b>Acompanhamento de Estoque</b> do "
            f"compartilhamento da área comercial, no arquivo <b>Acompanhamento - Comprador - "
            f"{escape(nome)}.xlsx</b>.", layout.AZUL),
    ])
    posicao = f"{lojas['data'].max():%d/%m/%Y}"
    return layout.moldura("Estoque da D-LIST: bloquear agora", f"{escape(nome)} · posição de "
                          f"{posicao}", corpo, "Este aviso só sai nos dias em que há loja ativa "
                          "sem estoque para bloquear.")


def avisos_de_estoque(lojas: pd.DataFrame, emails: dict[str, str]) -> list[dict]:
    """Um aviso por comprador que tem loja ativa e sem estoque. Sem nada para bloquear, vazio."""
    sem_estoque = lojas[lojas["situacao"] == acomp.BLOQUEAR_AGORA]
    avisos = []
    for nome in sorted(sem_estoque["comprador"].dropna().unique(), key=str):
        if not str(nome).strip() or nome == SEM_INFORMACAO:
            continue
        parte = lojas[lojas["comprador"] == nome]
        n = int((parte["situacao"] == acomp.BLOQUEAR_AGORA).sum())
        avisos.append({
            "tipo": "comprador", "destinatario": nome,
            "email": emails.get(str(nome).strip().lower(), ""),
            "assunto": f"D-LIST estoque: {n} {'loja' if n == 1 else 'lojas'} para bloquear hoje",
            "lojas_bloquear": n, "corpo_html": corpo_aviso_estoque(nome, parte),
        })
    return avisos


def gravar_json(nome: str, dados) -> None:
    """Guarda um resultado em `envio/` para a API entregar ao n8n."""
    config.ENVIO_DIR.mkdir(parents=True, exist_ok=True)
    (config.ENVIO_DIR / nome).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def ler_json(nome: str, padrao=None):
    caminho = config.ENVIO_DIR / nome
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else padrao


def gravar_avisos(avisos: list[dict]) -> None:
    """Guarda os avisos do dia para a API entregar ao n8n (lista vazia = nada a avisar)."""
    config.ENVIO_DIR.mkdir(parents=True, exist_ok=True)
    (config.ENVIO_DIR / ARQUIVO_AVISOS).write_text(
        json.dumps(avisos, ensure_ascii=False), encoding="utf-8")


def ler_avisos() -> list[dict]:
    caminho = config.ENVIO_DIR / ARQUIVO_AVISOS
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else []
