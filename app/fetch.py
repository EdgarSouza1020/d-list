"""Traz para a pasta de input os parquets que o gestor gera em uma pasta de rede (CIFS).

O compartilhamento é montado pelo sistema operacional (entrada no /etc/fstab com a opção `user`
e um arquivo de credenciais com permissão 600). O script não guarda senha: só pede ao sistema
para montar (`mount <ponto>`) se ainda não estiver montado. Veja deploy/README.md.
"""

import logging
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq

from app import config

log = logging.getLogger("d-list")

DIAS_ALERTA_ARQUIVO_VELHO = 2  # padrão: o gestor deveria ter gerado um arquivo mais novo que isso


class FetchError(RuntimeError):
    """Falha ao buscar um arquivo na pasta de rede."""


def ensure_mounted(ponto: str | Path | None) -> None:
    """Garante que o compartilhamento está montado. Sem ponto configurado, não faz nada
    (é o caso de quem usa uma pasta local)."""
    if not ponto:
        return
    ponto = Path(ponto)
    if os.path.ismount(ponto):
        return
    log.info("Montando %s...", ponto)
    resultado = subprocess.run(
        ["mount", str(ponto)], capture_output=True, text=True, check=False, timeout=60
    )
    if resultado.returncode != 0 or not os.path.ismount(ponto):
        raise FetchError(
            f"Não consegui montar {ponto}: {resultado.stderr.strip() or 'sem detalhes'}. "
            "Confira a entrada no /etc/fstab e o arquivo de credenciais."
        )


def latest_file(pasta: Path, padrao: str) -> Path:
    """Arquivo mais recente da pasta que combina com o padrão (ignora temporários do Office)."""
    if not pasta.is_dir():
        raise FetchError(f"Pasta de origem não encontrada: {pasta} (o CIFS está montado?)")
    candidatos = [c for c in pasta.glob(padrao) if c.is_file() and not c.name.startswith("~$")]
    if not candidatos:
        raise FetchError(f"Nenhum arquivo '{padrao}' em {pasta}")
    return max(candidatos, key=lambda c: c.stat().st_mtime)


def _validar_parquet(caminho: Path) -> int:
    """Confere que o arquivo é um parquet legível e devolve o número de linhas."""
    try:
        with caminho.open("rb") as aberto:  # nós fechamos o arquivo (no Windows travaria a troca)
            linhas = pq.ParquetFile(aberto).metadata.num_rows
    except Exception as erro:  # pylint: disable=broad-exception-caught
        raise FetchError(f"{caminho.name} não é um parquet válido: {erro}") from erro
    if linhas == 0:
        raise FetchError(f"{caminho.name} está vazio")
    return linhas


def fetch(
    pasta: Path, padrao: str, destino: Path, hoje: datetime | None = None,
    dias_alerta: int = DIAS_ALERTA_ARQUIVO_VELHO,
) -> dict:
    """Copia o arquivo mais recente de `pasta` para `destino` (só se mudou) e valida.

    A cópia é feita em um arquivo temporário e renomeada no fim, para nunca deixar um parquet
    pela metade no input. Devolve um resumo com o arquivo de origem, as linhas e avisos.
    """
    origem = latest_file(pasta, padrao)
    estat = origem.stat()
    atual = destino.exists() and (
        destino.stat().st_size == estat.st_size and destino.stat().st_mtime >= estat.st_mtime
    )
    if atual:
        linhas = _validar_parquet(destino)
        copiado = False
    else:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(destino.name + ".tmp")
        shutil.copy2(origem, temporario)
        try:
            linhas = _validar_parquet(temporario)
        except FetchError:
            temporario.unlink(missing_ok=True)
            raise
        os.replace(temporario, destino)
        copiado = True

    hoje = hoje or datetime.now()
    idade = (hoje - datetime.fromtimestamp(estat.st_mtime)).days
    avisos = []
    if idade > dias_alerta:
        avisos.append(f"{origem.name} foi gerado há {idade} dias: o gestor gerou um novo?")
    return {
        "origem": str(origem), "destino": str(destino), "copiado": copiado, "linhas": linhas,
        "gerado_em": datetime.fromtimestamp(estat.st_mtime).isoformat(timespec="minutes"),
        "avisos": avisos,
    }


def fetch_source(nome: str) -> dict:
    """Traz a fonte `nome` ('venda' ou 'estoque') conforme a configuração. Sem pasta de origem
    configurada, devolve um resumo 'ignorado' e usa o que já está no input."""
    fonte = config.FONTES[nome]
    if not fonte["pasta"]:
        log.info("Fonte '%s' sem pasta configurada: usando o que já está no input", nome)
        return {"origem": None, "ignorado": True, "avisos": []}
    ensure_mounted(config.CIFS_MOUNT_POINT)
    resumo = fetch(Path(fonte["pasta"]), fonte["padrao"], config.INPUT_DIR / fonte["destino"],
                   dias_alerta=fonte["alerta_dias"])
    log.info("%s: %s (%s linhas, copiado=%s)", nome, resumo["origem"], resumo["linhas"],
             resumo["copiado"])
    return resumo
