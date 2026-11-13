from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.resolve().parents[1]

INPUT_DIR = PROJECT_ROOT / "data" / "input"

OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
HISTORY_DIR = PROJECT_ROOT / "data" / "history"

# Unidades que pertencem ao grupo (as demais, como CDs, ficam de fora)
LOJAS_GRUPO = (
    "007", "009", "010", "011", "012", "013", "014", "015", "016", "017",
    "018", "019", "020", "021", "101", "102", "103", "104", "201", "202",
    "301", "401", "402", "403", "405", "406", "407", "410", "411",
)

# Resultado do cálculo (lido pelo app) e decisões dos gestores
RESULT_PATH = OUTPUT_DIR / "classificacao.parquet"
DECISIONS_DB = PROJECT_ROOT / "data" / "decisoes.db"
SERIES_PATH = OUTPUT_DIR / "serie_mensal.parquet"
MARKET_PATH = OUTPUT_DIR / "mercado.parquet"
ASSETS_DIR = PROJECT_ROOT / "assets"
