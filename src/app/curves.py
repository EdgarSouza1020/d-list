"""Curva ABC, usada tanto na nossa base quanto na do mercado."""

import numpy as np
import pandas as pd

CURVA_A = 0.80  # itens que, somados, fazem até 80% da venda do grupo
CURVA_B = 0.95  # de 80% a 95%; o resto é curva C


def abc_classes(df: pd.DataFrame, keys: list[str], value: str) -> pd.Series:
    """Curva A, B ou C de cada linha dentro do seu grupo (`keys`), pelo valor `value`.

    Olha o acumulado ANTES de cada item: o item que atravessa os 80% ainda é A, e o que
    atravessa os 95% ainda é B. Grupo sem venda fica todo em C.
    """
    ordenado = df.sort_values(value, ascending=False)
    grupo = ordenado.groupby(keys)[value]
    total = grupo.transform("sum")
    antes = (grupo.cumsum() - ordenado[value]) / total.where(total > 0)
    curva = np.select([antes < CURVA_A, antes < CURVA_B], ["A", "B"], default="C")
    return pd.Series(curva, index=ordenado.index).reindex(df.index)
