"""E-mails de quem recebe cada arquivo (fora do git: data/contatos.json).

Formato do arquivo:
    {
      "diretor": ["diretor@empresa.com.br"],
      "gerentes": {"Nome do gerente": "email"},
      "compradores": {"Nome do comprador": "email"},
      "gerente_do_comprador": {"Nome do comprador": "Nome do gerente"}
    }
`gerente_do_comprador` só é usado quando a base de vendas traz o gerente como "Sem informação".
"""

import json
from pathlib import Path

import pandas as pd

from app import config
from app.sales import SEM_INFORMACAO

VAZIO = {"diretor": [], "gerentes": {}, "compradores": {}, "gerente_do_comprador": {}}


def load_contacts(caminho: Path = config.CONTATOS_PATH) -> dict:
    """Lê os contatos. Arquivo ausente vira lista vazia (os pacotes saem marcados sem e-mail)."""
    if not caminho.exists():
        return {chave: type(valor)() for chave, valor in VAZIO.items()}
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return {chave: dados.get(chave, type(valor)()) for chave, valor in VAZIO.items()}


def assign_managers(df: pd.DataFrame, contatos: dict) -> pd.DataFrame:
    """Onde a base não informa o gerente, usa o gerente do comprador (se estiver nos contatos)."""
    if "gerente" not in df.columns or "comprador" not in df.columns:
        return df
    df = df.copy()
    sem_gerente = df["gerente"] == SEM_INFORMACAO
    padrao = df["comprador"].map(contatos["gerente_do_comprador"])
    df.loc[sem_gerente & padrao.notna(), "gerente"] = padrao[sem_gerente & padrao.notna()]
    return df


def attach_emails(pacotes: list[dict], contatos: dict) -> list[str]:
    """Acrescenta `email` e `cc` a cada pacote. Devolve quem ficou sem e-mail."""
    sem_email = []
    for pacote in pacotes:
        papel, nome = pacote["papel"], pacote["nome"]
        if papel == "diretor":
            destino, cc = list(contatos["diretor"]), []
        elif papel == "gerente":
            destino, cc = _lista(contatos["gerentes"].get(nome)), []
        else:
            destino = _lista(contatos["compradores"].get(nome))
            gerentes = contatos["gerentes"]
            cc = [e for g in pacote.get("gerentes", []) for e in _lista(gerentes.get(g))]
        pacote["email"], pacote["cc"] = destino, sorted(set(cc))
        if not destino:
            sem_email.append(f"{papel}: {nome}")
    return sem_email


def _lista(email: str | None) -> list[str]:
    return [email] if email else []
