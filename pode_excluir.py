
import pandas as pd
from app import config

df_estoquee = pd.read_parquet(config.ESTOQUE_PATH)

df_estoquee.to_excel(config.PROJECT_ROOT / "data" / "estoquee.xlsx")
