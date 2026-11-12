import pandas as pd

from app.transform import clean_data


def test_clean_data_remove_linhas_duplicadas():
    df = pd.DataFrame({"cliente": ["A", "A", "B"]})

    resultado = clean_data(df)

    assert len(resultado) == 2
