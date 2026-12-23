"""O que o n8n precisa para enviar os e-mails: lido do `manifest.csv` (relatórios do mês) e do
`pendencias.csv` (lembretes). O script não envia nada: o n8n recebe estas listas pela API."""

import json
from html import escape

import pandas as pd

from app import config
from app import email_layout as layout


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
