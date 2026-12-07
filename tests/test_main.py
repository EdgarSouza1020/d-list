import pytest

from main import plano


@pytest.mark.parametrize(
    "sem_calculo, so_calcular, relatorios, esperado",
    [
        (False, False, False, (True, True, True)),    # sem opção: faz tudo
        (False, True, False, (True, False, False)),   # só calcula (agendador diário)
        (False, False, True, (True, True, False)),    # calcula e gera relatórios, sem tela
        (True, False, False, (False, False, True)),   # só abre a tela
        (True, False, True, (False, True, False)),    # relatórios com o último cálculo
        (False, True, True, (True, True, False)),     # agendador do dia 10
    ],
)
def test_plano_diz_se_calcula_gera_relatorios_e_abre_a_tela(
    sem_calculo, so_calcular, relatorios, esperado
):
    assert plano(sem_calculo, so_calcular, relatorios) == esperado
