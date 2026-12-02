"""D-LIST: lê vendas, estoque e mercado, aplica a regra, gera o arquivo do Qlik e abre a tela.

    python main.py                  calcula a análise e abre a tela no navegador
    python main.py --sem-calculo    só abre a tela (usa o último cálculo)
    python main.py --so-calcular    só calcula, sem abrir o navegador (para o servidor)
    python main.py --relatorios     calcula e gera os relatórios mensais (comprador e diretoria)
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
    grupo.add_argument("--sem-calculo", action="store_true", help="só abre a tela")
    grupo.add_argument("--so-calcular", action="store_true", help="só calcula")
    parser.add_argument("--relatorios", action="store_true",
                        help="gera os relatórios mensais (um por comprador e o da diretoria)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not args.sem_calculo:
        if not _buscar_arquivos():
            return 1
        analise.main()
    if args.relatorios:
        pasta = relatorio.gerar_todos(pd.read_parquet(config.RESULT_PATH))
        print(f"Relatórios gerados em: {pasta}")
        return 0
    if args.so_calcular:
        return 0

    print("Abrindo a tela em http://localhost:8501 (Ctrl+C para fechar)...")
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(RAIZ / "streamlit_app.py")], cwd=RAIZ
    )


if __name__ == "__main__":
    sys.exit(main())
