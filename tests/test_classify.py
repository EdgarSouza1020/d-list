import pandas as pd

from app.classify import MIN_SKUS_SUBGRUPO
from app.classify import classify_items
from app.maturity import EM_MATURACAO, MADURO


def _classificar(metrics, min_skus=3):
    """Os testes de comportamento usam subgrupos pequenos: a trava de 15 itens é testada à parte."""
    return classify_items(metrics, min_skus=min_skus)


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
            "venda": [v * 12 for v in vendas],
            "margem": [v * 12 * (m or 0) for v, m in zip(vendas, margens)],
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
    r = _classificar(_subgrupo_de_8())

    assert list(r["quadrante"]) == [
        "estrela", "atencao", "estrela", "atencao", "nicho", "d_list", "nicho", "d_list",
    ]


def test_prioridade_alta_so_para_quem_esta_no_pior_quartil_de_margem_pct_e_unidades():
    r = _classificar(_subgrupo_de_8())

    assert r.loc[7, "prioridade"] == "alta"
    assert r.loc[5, "prioridade"] == "normal"
    assert r.loc[0, "prioridade"] == ""


def test_sugestoes_comecam_pelos_de_prioridade_alta():
    r = _classificar(_subgrupo_de_8())

    # Só a prioridade alta entra na lista: o item 5 é D-List, mas não está no pior quartil
    assert list(r["sugerido_dlist"]) == [False] * 7 + [True]


def test_limite_por_subgrupo_pequeno():
    # 4 SKUs: no máximo 1 sugestão (25%), e sempre ficam 3. Dois são D-LIST, só o pior sai.
    r = _classificar(_metricas([10, 20, 30, 40], [0.1, 0.2, 0.3, 0.4]))

    # A margem do subgrupo é 30%: quem tem exatamente 30% não está acima dela (atenção, não estrela)
    assert list(r["quadrante"]) == ["d_list", "d_list", "atencao", "estrela"]
    assert list(r["sugerido_dlist"]) == [True, False, False, False]


def test_subgrupo_com_menos_de_3_skus_nao_tem_comparacao():
    r = _classificar(_metricas([10, 20], [0.1, 0.2]))

    assert set(r["quadrante"]) == {"sem_comparaveis"}
    assert not r["sugerido_dlist"].any()


def test_item_em_maturacao_nao_e_avaliado_nem_entra_na_comparacao():
    avaliaveis = _metricas([10, 20, 30], [0.1, 0.2, 0.3])
    novo = _metricas([0], [None], estado=EM_MATURACAO)
    novo["cod_produto"] = "novo"

    r = _classificar(pd.concat([avaliaveis, novo], ignore_index=True))

    assert r.loc[3, "quadrante"] == "em_maturacao"
    assert not r.loc[3, "sugerido_dlist"]
    assert r.loc[0, "skus_no_subgrupo"] == 3


def test_bandeiras_sao_comparadas_separadamente():
    rede = _metricas([10, 20, 30, 40], [0.1, 0.2, 0.3, 0.4], bandeira="Rede Top")
    atacado = _metricas([1000, 2000, 3000, 4000], [0.1, 0.2, 0.3, 0.4], bandeira="Preceiro")

    r = _classificar(pd.concat([rede, atacado], ignore_index=True))

    # O pior de cada bandeira é D-LIST, mesmo com vendas 100 vezes maiores no atacado
    assert list(r.loc[[0, 4], "quadrante"]) == ["d_list", "d_list"]


def test_item_sem_venda_na_janela_fica_no_pior_lugar():
    r = _classificar(_metricas([0, 20, 30, 40], [None, 0.2, 0.3, 0.4]))

    assert r.loc[0, "quadrante"] == "d_list"


def test_posicao_no_subgrupo_1_e_o_melhor():
    r = _classificar(_subgrupo_de_8())

    assert list(r["posicao_venda_subgrupo"]) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert r.loc[0, "posicao_margem_subgrupo"] == 1  # 0.40 é a maior margem
    assert r.loc[3, "posicao_margem_subgrupo"] == 8  # 0.05 é a menor


def test_mediana_do_subgrupo_das_medianas_mensais_dos_itens():
    r = _classificar(_subgrupo_de_8())

    assert r.loc[0, "subgrupo_venda_mediana_mes"] == 65
    assert r.loc[0, "subgrupo_qtde_mediana_mes"] == 6.5


def test_margem_pct_do_subgrupo_e_a_margem_total_sobre_a_venda_total():
    r = _classificar(_subgrupo_de_8())

    # soma(venda x margem %) / soma(venda), com as vendas e margens do subgrupo de 8
    vendas = [100, 90, 80, 70, 60, 50, 40, 30]
    margens = [0.40, 0.10, 0.35, 0.05, 0.30, 0.15, 0.25, 0.06]
    esperado = sum(v * m for v, m in zip(vendas, margens)) / sum(vendas)
    assert abs(r.loc[0, "subgrupo_margem_pct"] - esperado) < 1e-9


def test_decil_da_venda_no_subgrupo_1_e_o_melhor_10_e_o_pior():
    vendas = [100, 90, 80, 70, 60, 50, 40, 30, 20, 10]
    r = _classificar(_metricas(vendas, [0.2] * 10))

    assert list(r["decil_venda_subgrupo"]) == list(range(1, 11))


def test_margem_alta_e_estar_acima_da_margem_do_subgrupo_e_nao_da_mediana_dos_itens():
    # Margem do subgrupo: (100x10% + 10x50% + 10x40% + 10x30%) / 130 = 16,9%. A mediana das
    # margens dos itens seria 35%: o item de 30% estaria abaixo dela, mas está acima de 16,9%.
    r = _classificar(_metricas([100, 10, 10, 10], [0.10, 0.50, 0.40, 0.30]))

    assert r.loc[3, "quadrante"] == "nicho"   # vende pouco, margem acima da do subgrupo
    assert r.loc[0, "quadrante"] == "atencao"  # vende muito, margem abaixo da do subgrupo


def test_item_com_90_dias_ou_mais_ja_e_analisado_e_entra_na_comparacao():
    base = _subgrupo_de_8()
    recem_maduro = _metricas([1], [0.01], estado=MADURO, subgrupo="s")
    recem_maduro["cod_produto"] = "novo"
    r = _classificar(pd.concat([base, recem_maduro], ignore_index=True))

    assert r.loc[8, "quadrante"] != "em_maturacao"
    assert (r.loc[:7, "skus_no_subgrupo"] == 9).all()


def test_item_da_curva_a_nao_e_sugerido_mesmo_cumprindo_os_criterios():
    # Quatro itens de venda parecida: todos são curva A. O de pior giro e pior margem cumpre os
    # critérios da D-LIST (prioridade alta), mas é curva A e fica de fora.
    r = _classificar(_metricas(
        [40, 30, 30, 30], [0.50, 0.20, 0.15, 0.10], unidades=[10, 5, 4, 3]
    ))

    assert r.loc[3, "prioridade"] == "alta"
    assert r.loc[3, "curva"] == "A"
    assert r.loc[3, "protegido_curva_a"]
    assert not r["sugerido_dlist"].any()
    assert "curva A" in r.loc[3, "motivo"]


def test_item_de_curva_b_ou_c_com_prioridade_alta_continua_sendo_sugerido():
    r = _classificar(_subgrupo_de_8())

    assert r.loc[7, "prioridade"] == "alta"
    assert r.loc[7, "curva"] in ("B", "C")
    assert not r.loc[7, "protegido_curva_a"]
    assert r.loc[7, "sugerido_dlist"]


def test_subgrupo_abaixo_do_minimo_de_itens_nao_e_analisado_com_a_trava_padrao():
    n = MIN_SKUS_SUBGRUPO - 1
    pequeno = _metricas([100 - 5 * i for i in range(n)], [0.1 + 0.02 * i for i in range(n)])

    r = classify_items(pequeno)

    assert set(r["quadrante"]) == {"sem_comparaveis"}
    assert not r["sugerido_dlist"].any()
    assert f"menos de {MIN_SKUS_SUBGRUPO} itens" in r.loc[0, "motivo"]


def test_subgrupo_com_o_minimo_de_itens_ou_mais_e_analisado():
    n = MIN_SKUS_SUBGRUPO
    grande = _metricas([200 - 5 * i for i in range(n)], [0.30 - 0.01 * i for i in range(n)])

    r = classify_items(grande)

    assert "sem_comparaveis" not in set(r["quadrante"])
    assert "d_list" in set(r["quadrante"])
