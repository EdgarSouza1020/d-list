import pandas as pd
import pytest

from app.market import (
    attach_market_context,
    market_performance,
    dedupe_market,
    normalize_market,
    rank_in_category,
    suggest_additions,
)


def _mercado(*linhas):
    """Cada linha: (bandeira, categoria, cod_barras, valor)."""
    return pd.DataFrame(
        [
            {
                "bandeira": b,
                "categoria": c,
                "cod_barras": cod,
                "item": f"item {cod}",
                "valor": valor,
                "unidades": 1.0,
                "valor_ano_ant": valor / 2,
                "unidades_ano_ant": 1.0,
            }
            for b, c, cod, valor in linhas
        ]
    )


def test_normalize_troca_canal_pela_bandeira_e_tira_zeros_a_esquerda():
    bruto = pd.DataFrame(
        {
            "Markets": ["L4L AS Int SC", "L4L C&C Int SC"],
            "Periods": ["YTD", "YTD"],
            "CATEGORIAS SCANTRACK": ["A", "A"],
            "ITEM": ["x", "y"],
            "BARCODE": ["0000037804893", "7891000100103"],
            "Vendas Valor": [10.0, None],
            "Vendas Valor Ano Ant": [None, None],
            "Vendas Unidades": [1.0, None],
            "Vendas Unidades Ano Ant": [None, None],
        }
    )

    resultado = normalize_market(bruto)

    assert list(resultado["bandeira"]) == ["Rede Top", "Preceiro"]
    assert list(resultado["cod_barras"]) == ["37804893", "7891000100103"]
    assert resultado["valor"].tolist() == [10.0, 0.0]


def test_normalize_recusa_canal_desconhecido():
    bruto = pd.DataFrame({"Markets": ["OUTRO"], "BARCODE": ["1"]})

    with pytest.raises(ValueError):
        normalize_market(bruto)


def test_dedupe_soma_valores_e_fica_com_a_categoria_da_linha_que_mais_vendeu():
    df = _mercado(
        ("Rede Top", "CAT A", "7891", 100.0),
        ("Rede Top", "CAT B", "7891", 900.0),
    )

    resultado = dedupe_market(df)

    assert len(resultado) == 1
    assert resultado["valor"].iloc[0] == 1000.0
    assert resultado["categoria"].iloc[0] == "CAT B"


def test_ranking_curva_e_quartil_dentro_da_categoria():
    # Total 100: o item 1 faz 70%, o 2 faz 20%, o 3 faz 8%, o 4 faz 2%.
    # Acumulado ANTES de cada item: 0%, 70%, 90%, 98%. O item que atravessa os 80% (o 2)
    # ainda é curva A; o que atravessa os 95% (o 3) ainda é B.
    df = _mercado(
        ("Rede Top", "CAT", "1", 70.0),
        ("Rede Top", "CAT", "2", 20.0),
        ("Rede Top", "CAT", "3", 8.0),
        ("Rede Top", "CAT", "4", 2.0),
    )

    r = rank_in_category(df).set_index("cod_barras")

    assert r["ranking"].to_dict() == {"1": 1, "2": 2, "3": 3, "4": 4}
    assert r["curva"].to_dict() == {"1": "A", "2": "A", "3": "B", "4": "C"}
    assert r["quartil"].to_dict() == {"1": 1, "2": 2, "3": 3, "4": 4}
    assert r.loc["1", "participacao"] == pytest.approx(0.70)


def test_ranking_nao_mistura_categorias_nem_bandeiras():
    df = _mercado(
        ("Rede Top", "CAT 1", "1", 10.0),
        ("Rede Top", "CAT 2", "2", 5000.0),
        ("Preceiro", "CAT 1", "3", 99999.0),
    )

    r = rank_in_category(df).set_index("cod_barras")

    assert r.loc["1", "ranking"] == 1
    assert r.loc["1", "curva"] == "A"


def test_item_novo_no_mercado_e_crescimento():
    df = _mercado(("Rede Top", "CAT", "1", 100.0))
    df.loc[0, "valor_ano_ant"] = None

    r = rank_in_category(df)

    assert r["novo_no_mercado"].iloc[0]
    assert pd.isna(r["crescimento"].iloc[0])


def test_attach_context_traz_a_posicao_no_mercado_e_deixa_vazio_quem_nao_aparece():
    ranked = rank_in_category(_mercado(("Rede Top", "CAT", "7891", 100.0)))
    candidatos = pd.DataFrame(
        {"bandeira": ["Rede Top", "Rede Top"], "cod_barras": ["7891", "0000"]}
    )

    r = attach_market_context(candidatos, ranked).set_index("cod_barras")

    assert r.loc["7891", "mercado_curva"] == "A"
    assert pd.isna(r.loc["0000", "mercado_ranking"])


def test_sugestao_de_cadastro_ignora_o_que_ja_temos_e_codigos_internos():
    ranked = rank_in_category(
        _mercado(
            ("Rede Top", "CAT", "7891000000001", 500.0),  # já temos
            ("Rede Top", "CAT", "7891000000002", 400.0),  # candidato
            ("Rede Top", "CAT", "123456", 300.0),  # código interno (menos de 8 dígitos)
            ("Rede Top", "CAT", "7891000000003", 200.0),  # candidato
            ("Rede Top", "OUTRA", "7891000000004", 999.0),  # outra categoria
        )
    )

    r = suggest_additions(ranked, {"7891000000001"}, "Rede Top", "CAT", top_n=5)

    assert list(r["cod_barras"]) == ["7891000000002", "7891000000003"]


def test_sugestao_aceita_codigo_de_8_digitos_como_o_do_heineken():
    ranked = rank_in_category(_mercado(("Rede Top", "CAT", "78936683", 500.0)))

    r = suggest_additions(ranked, set(), "Rede Top", "CAT")

    assert list(r["cod_barras"]) == ["78936683"]


def test_normalize_recusa_os_canais_sem_int():
    bruto = pd.DataFrame({"Markets": ["L4L AS SC"], "BARCODE": ["1"]})

    with pytest.raises(ValueError):
        normalize_market(bruto)


def test_dedupe_recalcula_preco_medio_depois_de_somar():
    df = _mercado(("Rede Top", "CAT", "7891", 100.0), ("Rede Top", "CAT", "7891", 300.0))
    df["unidades"] = [10.0, 10.0]

    resultado = dedupe_market(df)

    assert resultado["preco_medio"].iloc[0] == pytest.approx(20.0)  # 400 / 20


def test_performance_no_mercado_vem_da_curva_abc_da_categoria():
    df = pd.DataFrame({"mercado_curva": ["A", "B", "C", None]})

    resultado = market_performance(df)

    assert list(resultado["performance_mercado"]) == [
        "Boa performance no mercado", "Performance razoável no mercado",
        "Baixa performance no mercado", "Sem dado de mercado",
    ]


def test_periodo_do_mercado_e_valor_da_categoria_seguem_ate_o_resultado():
    bruto = pd.DataFrame(
        {
            "Markets": ["L4L AS Int SC"] * 2,
            "Periods": ["ult 52 sem - até s45 08/11/26"] * 2,
            "CATEGORIAS SCANTRACK": ["CERVEJA"] * 2,
            "ITEM": ["A", "B"],
            "BARCODE": ["111", "222"],
            "Vendas Valor": [300.0, 100.0],
            "Vendas Valor Ano Ant": [None, None],
            "Vendas Unidades": [10, 5],
            "Vendas Unidades Ano Ant": [None, None],
        }
    )

    r = rank_in_category(dedupe_market(normalize_market(bruto)))

    assert set(r["periodo"]) == {"ult 52 sem - até s45 08/11/26"}
    assert set(r["valor_categoria"]) == {400.0}


def test_normalize_traz_o_percentual_de_venda_em_promocao_como_fracao():
    bruto = pd.DataFrame({
        "Markets": ["L4L AS Int SC"], "Periods": ["YTD"], "CATEGORIAS SCANTRACK": ["A"],
        "ITEM": ["x"], "BARCODE": ["7891000100103"], "Vendas Valor": [10.0],
        "Vendas Valor Ano Ant": [None], "Vendas Unidades": [1.0], "Vendas Unidades Ano Ant": [None],
        "Importancia Vendas Valor Qualquer Promo": [34.5],
    })

    assert normalize_market(bruto).loc[0, "pct_oferta"] == pytest.approx(0.345)


def test_dedupe_pondera_o_percentual_de_promocao_pelo_valor():
    df = _mercado(("Rede Top", "A", "1", 300.0), ("Rede Top", "A", "1", 100.0))
    df["pct_oferta"] = [0.10, 0.50]  # 30 + 50 de 400 = 20%

    assert dedupe_market(df).loc[0, "pct_oferta"] == pytest.approx(0.20)
