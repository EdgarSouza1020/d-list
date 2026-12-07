import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # a pasta do projeto (onde está o main.py)


def carregar_env(arquivo: Path) -> None:
    """Lê o arquivo `.env` (linhas CHAVE=valor) e define as variáveis de ambiente que ainda não
    existem. É onde ficam as configurações de cada máquina (caminhos de rede etc.), fora do git."""
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip("\"'"))


carregar_env(PROJECT_ROOT / ".env")

# Em produção, a pasta de dados pode ficar fora do projeto: defina D_LIST_DATA_DIR
DATA_DIR = Path(os.environ.get("D_LIST_DATA_DIR", PROJECT_ROOT / "data"))
INPUT_DIR = DATA_DIR / "input"
OUTPUT_DIR = DATA_DIR / "output"

# Lojas de cada bandeira (as demais unidades, como CDs, ficam de fora do grupo)
LOJAS_POR_BANDEIRA = {
    "Preceiro": ("011", "014", "015", "017", "018", "405"),
    "Rede Top": (
        "007", "009", "010", "012", "013", "016", "019", "020", "021", "101", "102", "103",
        "104", "201", "202", "301", "401", "402", "403", "406", "407", "410", "411",
    ),
}
BANDEIRA_DA_LOJA = {
    loja: bandeira for bandeira, lojas in LOJAS_POR_BANDEIRA.items() for loja in lojas
}
LOJAS_GRUPO = tuple(sorted(BANDEIRA_DA_LOJA))

# Entradas
ESTOQUE_PATH = INPUT_DIR / "fato_produto_unidade_estoque.parquet"
MERCADO_PATH = INPUT_DIR / "export.xlsx"

# Relatórios mensais (um Excel por comprador e o da diretoria). Pode apontar para outra pasta.
RELATORIOS_DIR = Path(os.environ.get("D_LIST_RELATORIOS_DIR", OUTPUT_DIR / "relatorios"))
# E-mails de quem recebe os relatórios (colunas nome e email). Opcional; fora do git.
CONTATOS_PATH = DATA_DIR / "contatos.csv"

# Arquivos de trabalho (data/output): o que a tela lê e a lista em Excel para leitura
LISTA_PATH = OUTPUT_DIR / "lista_para_decidir.xlsx"
RESULT_PATH = OUTPUT_DIR / "classificacao.parquet"
FUNIL_PREVIO_PATH = OUTPUT_DIR / "funil_previo.parquet"  # de onde vêm os itens analisados
SERIES_PATH = OUTPUT_DIR / "serie_mensal.parquet"
MARKET_PATH = OUTPUT_DIR / "mercado.parquet"

# Arquivos que o gestor gera em uma pasta de rede (CIFS) e o script traz para o input.
# Em produção: monte o compartilhamento (ver deploy/README.md) e defina as variáveis abaixo.
CIFS_MOUNT_POINT = os.environ.get("D_LIST_CIFS_MOUNT_POINT")  # ex.: /mnt/gestor
FONTES = {
    "venda": {  # parquet quinzenal com as vendas mensais
        "pasta": os.environ.get("D_LIST_SALES_SOURCE_DIR"),
        "padrao": os.environ.get("D_LIST_SALES_PATTERN", "*.parquet"),
        "destino": "vendas.parquet",
    },
    "estoque": {  # parquet diário com o estoque por loja
        "pasta": os.environ.get("D_LIST_STOCK_SOURCE_DIR"),
        "padrao": os.environ.get("D_LIST_STOCK_PATTERN", "*.parquet"),
        "destino": ESTOQUE_PATH.name,
    },
}

# Onde o Qlik busca os dados: um parquet por tabela. É a pasta PUBLICADA, separada dos arquivos de
# trabalho. Defina D_LIST_QLIK_DIR (no .env) com o caminho de rede, por exemplo
# \\bi\Fonte de Dados\fato_dlist. Sem isso, grava em data/output/qlik (bom para testar).
QLIK_DIR = Path(os.environ.get("D_LIST_QLIK_DIR", OUTPUT_DIR / "qlik"))
# No Linux a pasta de rede é montada: com este ponto de montagem definido, o script confere (e
# tenta montar) antes de gravar. Sem isso, uma pasta não montada seria só uma pasta vazia no
# disco local, e os arquivos ficariam lá.
QLIK_MOUNT_POINT = os.environ.get("D_LIST_QLIK_MOUNT_POINT")  # ex.: /mnt/bi/fato_dlist
