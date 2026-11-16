import numpy as np
import pandas as pd

from app.evidence import (
    ALERTA,
    OK,
    brl,
    build_evidence,
    build_history,
    build_resume_block,
    build_summary,
    pct,
    product_profile,
    worst_position,
)


def _sku(**mudancas):
    base = {
        "venda_media_mes": 691.0, "pct_venda": 0.10, "qtde_media_mes": 4.0, "pct_unidades": 0.15,
        "margem_pct": 0.08, "pct_margem_pct": 0.10, "meses_com_venda": 3, "meses_na_janela": 12,
        "skus_no_subgrupo": 40, "departamento": "Mercearia", "grupo": "Cafe",
        "subgrupo": "Cafe Soluvel", "mercado_ranking": 900, "mercado_itens_categoria": 1000,
        "mercado_categoria": "CERVEJA", "mercado_curva": "C", "sinal_mercado": "confirma",
        "mercado_crescimento": np.nan, "pmv": 5.0, "mercado_preco_medio": 4.0,
        "valor_estoque": 0.0, "estoque_total": 0.0, "lojas_com_estoque": 0, "reentrada": False,
        "primeira_venda_confiavel": True,
    }
    base.update(mudancas)
    return pd.Series(base)


def _textos(sku):
    return [t for _, t in build_evidence(sku)]


def _status(sku, trecho):
    return [s for s, t in build_evidence(sku) if trecho in t]


def test_formatos_no_padrao_brasileiro():
    assert brl(26786.4) == "R$ 26.786"
    assert brl(6.9, 2) == "R$ 6,90"
    assert pct(0.428, 1) == "42,8%"


def test_posicao_contada_de_baixo_para_cima():
    assert worst_position(0.10, 40) == 4
    assert worst_position(0.0, 40) == 1


def test_linguagem_natural_sem_termos_estatisticos():
    textos = " ".join(_textos(_sku()))

    assert "é a 4ª pior em venda entre os 40 itens do subgrupo" in textos
    assert "percentil" not in textos and "quartil" not in textos and "melhor que" not in textos


def test_item_ruim_em_tudo_confirma_desempenho_e_mercado():
    sku = _sku()

    assert _status(sku, "Vende R$") == [OK]
    assert _status(sku, "Sai ") == [OK]
    assert _status(sku, "Margem de") == [OK]
    assert _status(sku, "Vendeu em 3 de 12") == [OK]
    assert _status(sku, "também vende pouco") == [OK]


def test_margem_negativa_avisa_que_vende_abaixo_do_custo():
    assert any("abaixo do custo" in t for t in _textos(_sku(margem_pct=-0.2)))


def test_mercado_que_contesta_crescendo_e_preco_acima_viram_alerta():
    sku = _sku(sinal_mercado="contesta", mercado_crescimento=0.30, pmv=6.0)

    assert _status(sku, "no mercado ele vende bem") == [ALERTA]
    assert _status(sku, "vende 30% mais") == [ALERTA]
    assert _status(sku, "Nosso preço") == [ALERTA]


def test_sem_dado_de_mercado_so_informa():
    assert any("Não encontramos" in t for t in _textos(_sku(mercado_ranking=np.nan)))


def test_estoque_parado_aparece_com_valor():
    sku = _sku(valor_estoque=1500.0, estoque_total=300.0, lojas_com_estoque=7)

    assert any("R$ 1.500 parados a custo" in t for t in _textos(sku))


def test_resumo_em_uma_frase():
    sku = _sku(valor_estoque=1500.0)

    assert build_summary(sku) == (
        "Vende pouco e tem margem baixa dentro do subgrupo; o mercado também vende pouco dele; "
        "há R$ 1.500 parados em estoque."
    )


def test_genero_correto_e_plural_nos_textos():
    sku = _sku(pct_margem_pct=0.0, pct_unidades=0.0, qtde_media_mes=1.0,
               valor_estoque=50.0, estoque_total=1.0, lojas_com_estoque=1)

    textos = " ".join(_textos(sku))

    assert "é a pior margem" in textos
    assert "é o pior giro" in textos
    assert "Sai 1 unidade por mês" in textos
    assert "Temos 1 unidade em 1 loja:" in textos


def test_item_sem_nenhuma_venda_nao_diz_que_vende_zero():
    sku = _sku(meses_com_venda=0, venda_media_mes=0.0, meses_na_janela=3)

    assert _textos(sku)[0] == "Não vendeu nada nos 3 meses avaliados."
    assert build_summary(sku).startswith("Não vendeu nada no período avaliado")


def _historia(**mudancas):
    base = {
        "reentrada": False, "primeira_venda_confiavel": True,
        "primeira_venda": pd.Timestamp("2026-03-01"),
        "primeira_venda_historica": pd.Timestamp("2026-03-01"),
        "ultima_venda": pd.Timestamp("2026-10-01"), "inicio_avaliacao": pd.Timestamp("2026-06-01"),
        "meses_avaliados": 5, "lojas_ativas": 7, "bandeira": "Preceiro",
        "subgrupo_venda_media": 250.0, "subgrupo_qtde_media": 14.0, "subgrupo_margem_pct": 0.27,
        "mercado_periodo": "ult 52 sem - até s45 08/11/26", "mercado_valor": 9352.27,
        "mercado_valor_categoria": 14763.0,
    }
    base.update(mudancas)
    return _sku(**base)


HOJE = pd.Timestamp("2026-11-16")


def test_perfil_novo_voltou_e_antigo():
    assert product_profile(_historia(), HOJE) == "Novo"
    assert product_profile(_historia(reentrada=True), HOJE) == "Voltou ao mix"
    antigo = _historia(primeira_venda=pd.Timestamp("2024-05-01"))
    assert product_profile(antigo, HOJE) == "Antigo"
    sem_data = _historia(primeira_venda_confiavel=False)
    assert product_profile(sem_data, HOJE) == "Antigo"


def test_historia_de_item_novo_conta_a_entrada_a_avaliacao_e_as_lojas():
    frases = build_history(_historia(), HOJE)

    assert frases[0] == "Item novo: entrou no sortimento em mar/26 (8 meses)."
    assert "A avaliação começou em jun/26" in frases[1] and "5 meses avaliados" in frases[1]
    assert "Atenção: ainda é pouco tempo de avaliação para decidir." in frases
    assert frases[-1] == "Ativo em 7 de 6 lojas da Preceiro."


def test_historia_de_item_que_voltou_ao_mix():
    sku = _historia(
        reentrada=True, primeira_venda_historica=pd.Timestamp("2024-02-01"),
        primeira_venda=pd.Timestamp("2026-04-01"),
    )

    assert "Vendia desde fev/24" in build_history(sku, HOJE)[0]
    assert "voltou em abr/26" in build_history(sku, HOJE)[0]


def test_historia_avisa_quando_a_ultima_venda_e_antiga():
    sku = _historia(ultima_venda=pd.Timestamp("2026-07-01"))

    assert "Última venda em jul/26." in build_history(sku, HOJE)


def test_bloco_de_resumo_lado_a_lado_com_o_subgrupo():
    sku = _historia(venda_media_mes=59.0, margem_pct=0.24, qtde_media_mes=8.0,
                    mercado_ranking=28, mercado_itens_categoria=31, mercado_curva="C")

    assert build_resume_block(sku).split("\n") == [
        "Subgrupo: Cafe Soluvel (Mercearia › Cafe)",
        "Média de venda do produto: R$ 59",
        "Média do subgrupo: R$ 250",
        "Margem do produto: 24%",
        "Margem média do subgrupo: 27%",
        "Venda unitária do produto: 8",
        "Venda unitária do subgrupo: 14",
        "Categoria do mercado: CERVEJA",
        "Período do mercado: ult 52 sem - até s45 08/11/26",
        "Faturamento do item no mercado: R$ 9.352",
        "Faturamento da categoria no mercado: R$ 14.763",
        "Classificação do mercado: C",
        "Rank do mercado: 28º / 31",
    ]


def test_resumo_sem_dado_de_mercado_avisa_que_nao_encontrou():
    linhas = build_resume_block(_historia(mercado_ranking=np.nan)).split("\n")

    assert linhas[-1] == "Mercado: item não encontrado na pesquisa"


def test_historia_de_item_antigo_sem_data_real_fala_do_ano_movel():
    sku = _historia(primeira_venda_confiavel=False, primeira_venda=pd.Timestamp("2024-01-01"),
                    meses_avaliados=31, meses_na_janela=12)

    frases = build_history(sku, HOJE)

    assert "a data real de entrada é anterior" in frases[0]
    assert frases[1] == "Avaliado nos últimos 12 meses (o ano móvel inteiro)."
