"""D-LIST: lê vendas, estoque e mercado, aplica a regra e entrega os resultados.

    python main.py                   FAZ TUDO: calcula, grava os arquivos do Qlik, gera os
                                     relatórios (comprador e diretoria) e abre a tela
    python main.py --so-calcular     só calcula e grava os arquivos do Qlik (agendador)
    python main.py --relatorios      calcula e gera os relatórios, sem abrir a tela (agendador
                                     do dia 10)
    python main.py --sem-calculo     só abre a tela, com o último cálculo (rápido)
    python main.py --sem-calculo --relatorios    gera os relatórios com o último cálculo

Se as pastas de rede do gestor estiverem configuradas (ver deploy/README.md), traz antes os
arquivos mais novos.
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd

from app import analise, config, relatorio
from app.fetch import FetchError, fetch_source

RAIZ = Path(__file__).resolve().parent


def plano(sem_calculo: bool, so_calcular: bool, relatorios: bool) -> tuple[bool, bool, bool]:
    """O que fazer, a partir das opções: (calcular, gerar relatórios, abrir a tela).

    Sem nenhuma opção, faz tudo.
    """
    sem_opcao = not (sem_calculo or so_calcular or relatorios)
    calcular = not sem_calculo
    gerar_relatorios = relatorios or sem_opcao
    abrir_tela = sem_opcao or (sem_calculo and not relatorios)
    return calcular, gerar_relatorios, abrir_tela


def _buscar_arquivos() -> bool:
    try:
        for fonte in ("venda", "estoque"):
            for aviso in fetch_source(fonte)["avisos"]:
                logging.warning(aviso)
    except FetchError as erro:
        logging.error("Não consegui buscar os arquivos do gestor: %s", erro)
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="D-LIST: análise de sortimento.")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--sem-calculo", action="store_true",
                       help="não calcula: usa o último cálculo")
    grupo.add_argument("--so-calcular", action="store_true",
                       help="só calcula e grava os arquivos do Qlik")
    parser.add_argument("--relatorios", action="store_true",
                        help="gera os relatórios (um por comprador e o da diretoria), sem a tela")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    calcular, gerar_relatorios, abrir_tela = plano(
        args.sem_calculo, args.so_calcular, args.relatorios
    )
    if calcular:
        if not _buscar_arquivos():
            return 1
        analise.main()
    if gerar_relatorios:
        pasta = relatorio.gerar_todos(pd.read_parquet(config.RESULT_PATH))
        print(f"Relatórios gerados em: {pasta}")
    if not abrir_tela:
        return 0

    print("Abrindo a tela em http://localhost:8501 (Ctrl+C para fechar)...")
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(RAIZ / "streamlit_app.py")], cwd=RAIZ
    )


if __name__ == "__main__":
    sys.exit(main())
