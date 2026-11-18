"""D-LIST: lê as vendas, o estoque e o mercado, aplica a regra e gera o arquivo do Qlik.

    python main.py

Se as pastas de rede do gestor estiverem configuradas (ver deploy/README.md), traz antes os
arquivos mais novos. Saída: data/output/dlist_qlik.xlsx.
"""

import logging
import sys

from app import analise
from app.fetch import FetchError, fetch_source


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        for fonte in ("venda", "estoque"):
            for aviso in fetch_source(fonte)["avisos"]:
                logging.warning(aviso)
    except FetchError as erro:
        logging.error("Não consegui buscar os arquivos do gestor: %s", erro)
        return 1
    analise.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
