"""D-LIST: roda a análise e abre a tela.

    python main.py                  calcula a análise e abre a tela no navegador
    python main.py --sem-calculo    só abre a tela (usa o último cálculo)
    python main.py --so-calcular    só calcula, sem abrir o navegador (para o servidor)
"""

import argparse
import subprocess
import sys
from pathlib import Path

from app import analise

RAIZ = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="D-LIST: análise de sortimento.")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--sem-calculo", action="store_true", help="só abre a tela")
    grupo.add_argument("--so-calcular", action="store_true", help="só calcula")
    args = parser.parse_args()

    if not args.sem_calculo:
        print("Calculando a análise (cerca de 2 minutos)...")
        analise.main()
        print("Análise pronta.")
    if args.so_calcular:
        return 0

    print("Abrindo a tela em http://localhost:8501 (Ctrl+C para fechar)...")
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(RAIZ / "streamlit_app.py")], cwd=RAIZ
    )


if __name__ == "__main__":
    sys.exit(main())
