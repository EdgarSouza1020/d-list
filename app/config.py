import os
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.parent  # a pasta do projeto (onde está o main.py)

# Em produção, a pasta de dados pode ficar fora do projeto: defina D_LIST_DATA_DIR
DATA_DIR = Path(os.environ.get("D_LIST_DATA_DIR", PROJECT_ROOT / "data"))

INPUT_DIR = DATA_DIR / "input"

OUTPUT_DIR = DATA_DIR / "output"
HISTORY_DIR = DATA_DIR / "history"
LOGS_DIR = DATA_DIR / "logs"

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

# Resultado do cálculo (lido pelo app) e decisões dos gestores
RESULT_PATH = OUTPUT_DIR / "classificacao.parquet"
DECISIONS_DB = DATA_DIR / "decisoes.db"
SERIES_PATH = OUTPUT_DIR / "serie_mensal.parquet"
MARKET_PATH = OUTPUT_DIR / "mercado.parquet"
MONTHLY_PATH = OUTPUT_DIR / "acompanhamento_mensal.parquet"  # entradas e saídas por mês
# Foto mensal do funil dos itens novos. NÃO dá para recalcular o passado: faça backup.
NOVOS_HISTORY_PATH = DATA_DIR / "historico_novos.parquet"
TEMPLATE_PPTX = INPUT_DIR / "template_oficial.pptx"
PPTX_PATH = OUTPUT_DIR / "acompanhamento_dlist.pptx"
ASSETS_DIR = PROJECT_ROOT / "assets"

# Nomes das lojas, para os relatórios ("007 - Bela Vista")
NOMES_LOJAS = {
    "015": "Camboriú", "018": "Camboriu Rio Pequeno", "014": "São Francisco Do Sul",
    "405": "Br 470", "011": "São Domingos", "017": "Rodeio", "201": "Ibirama",
    "301": "Lontras", "019": "Fortaleza", "403": "Pomerode", "101": "Itoupava Central",
    "020": "Escola Agricola", "202": "Presidente Getúlio", "010": "Gravatá",
    "407": "Gaspar Centro", "103": "Tribess", "016": "Barra Velha", "007": "Bela Vista",
    "401": "Rio Dos Cedros", "104": "Velha Central", "021": "Belchior Central",
    "402": "Tapajos", "009": "General Osorio", "411": "Marg.Esq.Gaspar", "012": "Piçarras",
    "410": "Santa Terezinha", "102": "Marg.Esq.Bnu", "013": "Penha", "406": "Coloninha",
}

# Regras do fluxo de aprovação
PRAZO_PARECER_DIAS = 3  # o comprador dá o parecer; depois disso, o arquivo vai para o gerente
PRAZO_DECISAO_DIAS = 7  # prazo do gerente (conta do envio do consolidado); depois, lembrete diário
RECUSA_MESES = 6  # item recusado fica de fora por este tempo e depois volta a ser sugerido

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
        "destino": "fato_produto_unidade_estoque.parquet",
    },
}
CONTATOS_PATH = DATA_DIR / "contatos.json"  # e-mails (fora do git)
