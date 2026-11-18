import pandas as pd
import pytest

from app.classify import add_list, classify_items
from app.maturity import EM_MATURACAO, MADURO, POUCOS_DADOS


def _metricas(vendas, margens, cash=None, unidades=None, subgrupo="s", bandeira="Rede Top",
              estado=MADURO):
    n = len(vendas)
    return pd.DataFrame(
        {
            "bandeira": bandeira,
            "grupo": "g",
            "subgrupo": subgrupo,
            "cod_produto": [f"{subgrupo}{i}" for i in range(n)],
            "estado": estado,
            "venda_media_mes": vendas,
            "margem_pct": margens,
            "margem_cash_media_mes": cash or [v * 0.2 for v in vendas],
            "qtde_media_mes": unidades or [v / 10 for v in vendas],
            "venda_mediana_mes": vendas,
            "qtde_mediana_mes": unidades or [v / 10 for v in vendas],
            "margem_pct_mediana_mes": margens,
        }
    )


def _subgrupo_de_8():
    return _metricas(
        vendas=[100, 90, 80, 70, 60, 50, 40, 30],
        margens=[0.40, 0.10, 0.35, 0.05, 0.30, 0.15, 0.25, 0.06],
        cash=[50, 40, 45, 35, 30, 38, 25, 5],
        unidades=[10, 9, 8, 7, 6, 5, 4, 1],
    )


def test_quadrantes_pela_mediana_do_subgrupo():
    r = classify_items(_subgrupo_de_8())

    assert list(r["quadrante"]) == [
        "estrela", "atencao", "estrela", "atencao", "nicho", "d_list", "nicho", "d_list",
    ]


def test_prioridade_alta_so_para_quem_esta_no_pior_quartil_de_margem_pct_e_unidades():
    r = classify_items(_subgrupo_de_8())

    assert r.loc[7, "prioridade"] == "alta"
    assert r.loc[5, "prioridade"] == "normal"
    assert r.loc[0, "prioridade"] == ""


def test_sugestoes_comecam_pelos_de_prioridade_alta():
    r = classify_items(_subgrupo_de_8())

    assert list(r["sugerido_dlist"]) == [False] * 5 + [True, False, True]


def test_limite_por_subgrupo_pequeno():
    # 4 SKUs: no máximo 1 sugestão (25%), e sempre ficam 3. Dois são D-LIST, só o pior sai.
    r = classify_items(_metricas([10, 20, 30, 40], [0.1, 0.2, 0.3, 0.4]))

    assert list(r["quadrante"]) == ["d_list", "d_list", "estrela", "estrela"]
    assert list(r["sugerido_dlist"]) == [True, False, False, False]


def test_subgrupo_com_menos_de_3_skus_nao_tem_comparacao():
    r = classify_items(_metricas([10, 20], [0.1, 0.2]))

    assert set(r["quadrante"]) == {"sem_comparaveis"}
    assert not r["sugerido_dlist"].any()


def test_item_em_maturacao_nao_e_avaliado_nem_entra_na_comparacao():
    avaliaveis = _metricas([10, 20, 30], [0.1, 0.2, 0.3])
    novo = _metricas([0], [None], estado=EM_MATURACAO)
    novo["cod_produto"] = "novo"

    r = classify_items(pd.concat([avaliaveis, novo], ignore_index=True))

    assert r.loc[3, "quadrante"] == "em_maturacao"
    assert not r.loc[3, "sugerido_dlist"]
    assert r.loc[0, "skus_no_subgrupo"] == 3


def test_bandeiras_sao_comparadas_separadamente():
    rede = _metricas([10, 20, 30, 40], [0.1, 0.2, 0.3, 0.4], bandeira="Rede Top")
    atacado = _metricas([1000, 2000, 3000, 4000], [0.1, 0.2, 0.3, 0.4], bandeira="Preceiro")

    r = classify_items(pd.concat([rede, atacado], ignore_index=True))

    # O pior de cada bandeira é D-LIST, mesmo com vendas 100 vezes maiores no atacado
    assert list(r.loc[[0, 4], "quadrante"]) == ["d_list", "d_list"]


def test_item_sem_venda_na_janela_fica_no_pior_lugar():
    r = classify_items(_metricas([0, 20, 30, 40], [None, 0.2, 0.3, 0.4]))

    assert r.loc[0, "quadrante"] == "d_list"


def test_lista_principal_so_com_prioridade_alta_e_o_mercado_nao_vetando():
    df = pd.DataFrame(
        {
            "sugerido_dlist": [True, True, True, True, False],
            "prioridade": ["alta", "alta", "normal", "alta", "alta"],
            "sinal_mercado": ["confirma", "neutro", "neutro", "contesta", "confirma"],
        }
    )

    resultado = add_list(df)

    assert list(resultado["lista"]) == ["principal", "principal", "outros", "revisar", ""]


def test_modos_do_mercado_mudam_o_tamanho_da_lista_principal():
    df = pd.DataFrame(
        {
            "sugerido_dlist": [True] * 4,
            "prioridade": ["alta"] * 4,
            "sinal_mercado": ["confirma", "neutro", "sem_dado", "contesta"],
        }
    )

    padrao = list(add_list(df)["lista"])
    rigido = list(add_list(df, "confirma")["lista"])
    ignora = list(add_list(df, "ignora")["lista"])

    assert padrao == ["principal", "principal", "principal", "revisar"]
    assert rigido == ["principal", "revisar", "revisar", "revisar"]
    assert ignora == ["principal"] * 4


def test_modo_de_mercado_desconhecido_e_recusado():
    df = pd.DataFrame({"sugerido_dlist": [True], "prioridade": ["alta"], "sinal_mercado": ["x"]})

    with pytest.raises(ValueError, match="desconhecido"):
        add_list(df, "talvez")


def test_medianas_do_subgrupo_para_comparar_com_cada_sku():
    r = classify_items(_subgrupo_de_8())

    assert r.loc[0, "subgrupo_venda_mediana"] == 65  # mediana de 100..30
    assert r.loc[0, "subgrupo_qtde_mediana"] == 6.5
    assert abs(r.loc[0, "subgrupo_margem_mediana"] - 0.20) < 1e-9


def test_item_com_poucos_meses_de_venda_nao_e_analisado_nem_entra_na_comparacao():
    base = _subgrupo_de_8()
    novo = _metricas([1], [0.01], estado=POUCOS_DADOS, subgrupo="s")
    novo["cod_produto"] = "novo"
    r = classify_items(pd.concat([base, novo], ignore_index=True))

    assert r.loc[8, "quadrante"] == "poucos_dados"
    assert not r.loc[8, "sugerido_dlist"]
    assert (r.loc[:7, "skus_no_subgrupo"] == 8).all()
    assert "Poucos meses" in r.loc[8, "motivo"]


def test_posicao_no_subgrupo_1_e_o_melhor():
    r = classify_items(_subgrupo_de_8())

    assert list(r["posicao_venda_subgrupo"]) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert r.loc[0, "posicao_margem_subgrupo"] == 1  # 0.40 é a maior margem
    assert r.loc[3, "posicao_margem_subgrupo"] == 8  # 0.05 é a menor


def test_mediana_do_subgrupo_das_medianas_mensais_dos_itens():
    r = classify_items(_subgrupo_de_8())

    assert r.loc[0, "subgrupo_venda_mediana_mes"] == 65
    assert r.loc[0, "subgrupo_qtde_mediana_mes"] == 6.5
