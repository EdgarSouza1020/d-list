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
        "022",  # Porto Belo, loja nova
    ),
}
BANDEIRA_DA_LOJA = {
    loja: bandeira for bandeira, lojas in LOJAS_POR_BANDEIRA.items() for loja in lojas
}
LOJAS_GRUPO = tuple(sorted(BANDEIRA_DA_LOJA))

# Entradas
ESTOQUE_PATH = INPUT_DIR / "fato_produto_unidade_estoque.parquet"
# Provisório: enquanto o parquet de estoque não for atualizado, vale o Excel mais novo
# estoque_*.xlsx desta pasta (só quantidade e custo; o status vem do parquet).
ESTOQUE_EXCEL_GLOB = "estoque_*.xlsx"
MERCADO_PATH = INPUT_DIR / "export.xlsx"  # exportação do Nielsen
# O relatório de mercado é baixado do NielsenIQ uma vez por mês (main.py --mercado, dia 7). O
# usuário e a senha ficam nas variáveis NIELSEN_USUARIO e NIELSEN_SENHA, nunca no código.
NIELSEN_URL = os.environ.get(
    "D_LIST_NIELSEN_URL", "https://calatam.connect.nielseniq.com/discover/report/flow/"
    "CALATAM-1227183014560301149/CALATAM-1227183014560301149")

# O que é entregue às pessoas fica na pasta compartilhada da área comercial. Defina
# D_LIST_PASTA_COMPARTILHADA e as três subpastas saem sozinhas:
#   Relatorios/AAAA-MM/   só o Excel de cada comprador e o da diretoria
#   Aprovacao/AAAA-MM/    a planilha de aprovação de cada comprador (comprador e gerente aprovam)
#   Acompanhamento de Estoque/  o acompanhamento diário do estoque dos itens aprovados
# Sem ela, tudo fica em data/output. Cada subpasta ainda pode ser trocada pela sua variável.
PASTA_COMPARTILHADA = os.environ.get("D_LIST_PASTA_COMPARTILHADA")


def _pasta_de_entrega(variavel: str, subpasta: str) -> Path:
    if os.environ.get(variavel):
        return Path(os.environ[variavel])
    if PASTA_COMPARTILHADA:
        return Path(PASTA_COMPARTILHADA) / subpasta
    return OUTPUT_DIR / subpasta.lower()


RELATORIOS_DIR = _pasta_de_entrega("D_LIST_RELATORIOS_DIR", "Relatorios")
APROVACAO_DIR = _pasta_de_entrega("D_LIST_APROVACAO_DIR", "Aprovacao")
ACOMPANHAMENTO_DIR = _pasta_de_entrega("D_LIST_ACOMPANHAMENTO_DIR", "Acompanhamento de Estoque")
# Material de envio do n8n (manifest.csv, texto HTML dos e-mails e pendencias.csv): é de trabalho,
# não é para o time comercial. Fica no servidor, nunca na pasta compartilhada.
ENVIO_DIR = Path(os.environ.get("D_LIST_ENVIO_DIR") or OUTPUT_DIR / "envio")
# Uma foto do estoque por dia dos itens aprovados (para mostrar a variação desde o início)
HISTORICO_ESTOQUE_PATH = OUTPUT_DIR / "historico_estoque.parquet"
# E-mails de quem recebe os relatórios (colunas nome e email). Opcional; fora do git.
CONTATOS_PATH = DATA_DIR / "contatos.csv"

# Arquivos de trabalho (data/output): o que a tela lê e a lista em Excel para leitura
MERCADO_HISTORICO_DIR = OUTPUT_DIR / "mercado_historico"  # uma cópia de cada download do Nielsen
NIELSEN_DOWNLOAD_DIR = OUTPUT_DIR / "nielsen_download"  # onde o Chrome baixa (apagado no fim)
NIELSEN_DEBUG_DIR = OUTPUT_DIR / "nielsen_debug"  # foto e HTML da tela quando a raspagem falha
LISTA_PATH = OUTPUT_DIR / "lista_para_decidir.xlsx"
RESULT_PATH = OUTPUT_DIR / "classificacao.parquet"
FUNIL_PREVIO_PATH = OUTPUT_DIR / "funil_previo.parquet"  # de onde vêm os itens analisados
SERIES_PATH = OUTPUT_DIR / "serie_mensal.parquet"
MARKET_PATH = OUTPUT_DIR / "mercado.parquet"

# Arquivos que o gestor gera em uma pasta de rede (CIFS) e o script traz para o input.
# Em produção: monte o compartilhamento (ver deploy/README.md) e defina as variáveis abaixo.
CIFS_MOUNT_POINT = os.environ.get("D_LIST_CIFS_MOUNT_POINT")  # ex.: /mnt/gestor
FONTES = {
    "venda": {  # parquet mensal com as vendas mensais (o gestor gera até o dia 10)
        "alerta_dias": 40,
        "pasta": os.environ.get("D_LIST_SALES_SOURCE_DIR"),
        "padrao": os.environ.get("D_LIST_SALES_PATTERN", "*.parquet"),
        "destino": "vendas.parquet",
    },
    "estoque": {  # parquet diário com o estoque por loja
        "alerta_dias": 2,
        "pasta": os.environ.get("D_LIST_STOCK_SOURCE_DIR"),
        "padrao": os.environ.get("D_LIST_STOCK_PATTERN", "*.parquet"),
        "destino": ESTOQUE_PATH.name,
    },
}
