from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.resolve().parents[1]

INPUT_DIR = PROJECT_ROOT / "data" / "input"

OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
HISTORY_DIR = PROJECT_ROOT / "data" / "history"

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
DECISIONS_DB = PROJECT_ROOT / "data" / "decisoes.db"
SERIES_PATH = OUTPUT_DIR / "serie_mensal.parquet"
MARKET_PATH = OUTPUT_DIR / "mercado.parquet"
ASSETS_DIR = PROJECT_ROOT / "assets"
