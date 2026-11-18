import pandas as pd
import pytest

from app.novos import (
    BOA_SIT, D_LIST_SIT, EM_AVALIACAO_SIT, EM_MATURACAO_SIT, base_mensal, marcar_alertas,
    marcar_novos, mes_saidas_confirmadas, quebra, resumo_novos,
)

HOJE = pd.Timestamp("2026-11-17")


def _item(cod, estado, primeira_venda, sugerido=False, confiavel=True, **extra):
    return {
        "bandeira": "Rede Top", "cod_produto": cod, "grupo": "g", "subgrupo": "s",
        "estado": estado, "primeira_venda": pd.Timestamp(primeira_venda),
        "primeira_venda_confiavel": confiavel, "sugerido_dlist": sugerido,
        "qtde_media_mes": 0.0, "margem_pct": None, **extra,
    }


def test_so_conta_como_novo_quem_comecou_nos_ultimos_6_meses():
    df = pd.DataFrame([
        _item("a", "em_maturacao", "2026-10-01"),
        _item("b", "poucos_dados", "2026-07-01"),
        _item("c", "maduro", "2026-05-01"),
        _item("d", "maduro", "2026-04-01"),                    # fora da janela
        _item("e", "maduro", "2026-09-01", confiavel=False),   # data da base, não confiável
        _item("f", "maduro", "2026-05-01", sugerido=True),
    ])

    r = marcar_novos(df, HOJE)

    assert list(r["situacao_novo"]) == [
        EM_MATURACAO_SIT, EM_AVALIACAO_SIT, BOA_SIT, "", "", D_LIST_SIT,
    ]


def test_resumo_conta_cada_situacao_e_o_total():
    df = marcar_novos(pd.DataFrame([
        _item("a", "em_maturacao", "2026-10-01"),
        _item("b", "maduro", "2026-05-01", sugerido=True),
        _item("c", "maduro", "2020-01-01"),
    ]), HOJE).assign(alerta_maturacao=False)

    total = resumo_novos(df, HOJE).set_index("bandeira").loc["Total"]

    assert (total["sortimento"], total["novos_6m"]) == (3, 2)
    assert total[EM_MATURACAO_SIT] == 1 and total[D_LIST_SIT] == 1


def _subgrupo_maduro():
    # 8 itens maduros: no pior quartil de unidades ficam os que vendem até 20
    return [
        _item(f"m{i}", "maduro", "2020-01-01", qtde_media_mes=q, margem_pct=m)
        for i, (q, m) in enumerate(
            [(20, .10), (40, .20), (60, .25), (80, .30), (100, .35), (120, .30), (140, .4),
             (160, .45)]
        )
    ]


def _serie(cod, unidades, margem_pct, meses=("2026-08-01", "2026-09-01", "2026-10-01")):
    return pd.DataFrame({
        "bandeira": "Rede Top", "cod_produto": cod,
        "mes_ref": pd.to_datetime(list(meses)),
        "venda": 100.0, "qtde": unidades, "margem": 100.0 * margem_pct,
    })


def test_item_em_maturacao_fraco_gera_alerta_mas_nao_sugestao():
    fraco = _item("novo", "em_maturacao", "2026-08-01")
    df = marcar_novos(pd.DataFrame([*_subgrupo_maduro(), fraco]), HOJE)
    # Venda desde Set/Out (o mês de entrada, Ago, não conta): 5 un./mês e 5% de margem
    serie = _serie("novo", 5, 0.05, meses=("2026-08-01", "2026-09-01", "2026-10-01"))

    r = marcar_alertas(df, serie).set_index("cod_produto")

    assert r.loc["novo", "alerta_maturacao"]
    assert "pior quartil" in r.loc["novo", "alerta_motivo"]
    assert not r.loc["novo", "sugerido_dlist"]


def test_item_novo_forte_nao_gera_alerta():
    forte = _item("novo", "em_maturacao", "2026-08-01")
    df = marcar_novos(pd.DataFrame([*_subgrupo_maduro(), forte]), HOJE)

    r = marcar_alertas(df, _serie("novo", 200, 0.40)).set_index("cod_produto")

    assert not r.loc["novo", "alerta_maturacao"]


def test_alerta_exige_pelo_menos_dois_meses_de_venda_depois_do_primeiro():
    novo = _item("novo", "em_maturacao", "2026-10-01")
    df = marcar_novos(pd.DataFrame([*_subgrupo_maduro(), novo]), HOJE)

    r = marcar_alertas(df, _serie("novo", 1, 0.0, meses=("2026-10-01",))).set_index("cod_produto")

    assert not r.loc["novo", "alerta_maturacao"]


def test_item_maduro_nunca_recebe_alerta():
    df = marcar_novos(pd.DataFrame(_subgrupo_maduro()), HOJE)

    assert not marcar_alertas(df, _serie("m0", 1, 0.0))["alerta_maturacao"].any()


def _vendas(linhas):
    """linhas: (cod, 'AAAA-MM', venda). Dois itens ocupam o histórico para fixar o início."""
    base = pd.DataFrame(linhas, columns=["cod_produto", "mes", "venda"])
    return pd.DataFrame({
        "bandeira": "Rede Top", "cod_produto": base["cod_produto"],
        "mes_ref": pd.to_datetime(base["mes"] + "-01"), "venda": base["venda"],
        "qtde": 1.0, "margem": base["venda"] * 0.2, "departamento": "Bazar",
        "grupo": "g", "subgrupo": "s", "comprador": "Ana", "gerente": "Bia",
    })


def test_base_mensal_conta_entradas_saidas_e_venda_dos_novos():
    meses = pd.period_range("2026-01", "2026-10", freq="M").astype(str)
    vendas = _vendas(
        [("estavel", m, 1000) for m in meses]                      # vende o tempo todo
        + [("novo", m, 200) for m in meses[-3:]]                    # entra em Ago/26
        + [("saiu", m, 300) for m in meses[:4]]                     # última venda em Abr/26
    )

    base = base_mensal(vendas, HOJE)
    por_mes = base.groupby("mes")[["entraram", "sairam", "venda_novos", "venda_total",
                                   "venda_perdida"]].sum()

    assert por_mes.loc["2026-08-01", "entraram"] == 1
    assert por_mes.loc["2026-08-01", "venda_novos"] == 200
    assert por_mes.loc["2026-08-01", "venda_total"] == 1200
    # "estavel" e "saiu" começam no primeiro mês da base: a data de entrada não é confiável
    assert por_mes["entraram"].sum() == 1
    assert por_mes.loc["2026-05-01", "sairam"] == 1
    assert por_mes.loc["2026-05-01", "venda_perdida"] == 300
    assert por_mes["sairam"].sum() == 1


def test_saida_so_e_confirmada_apos_3_meses_sem_vender():
    meses = pd.period_range("2026-01", "2026-10", freq="M").astype(str)

    def saidas(ultimo_mes_de_venda: int) -> float:
        vendas = _vendas(
            [("estavel", m, 1000) for m in meses]
            + [("parou", m, 300) for m in meses[:ultimo_mes_de_venda]]
        )
        return base_mensal(vendas, HOJE)["sairam"].sum()

    assert saidas(7) == 1  # última venda em Jul: Ago, Set e Out sem vender, saiu
    assert saidas(8) == 0  # última venda em Ago: só 2 meses sem vender, ainda não saiu


def test_quebra_junta_entradas_do_mes_e_saidas_do_mes_confirmado():
    base = pd.DataFrame({
        "mes": pd.to_datetime(["2026-10-01", "2026-07-01"]), "bandeira": "Rede Top",
        "departamento": "Bazar", "grupo": "g", "subgrupo": "s", "comprador": "Ana",
        "gerente": "Bia", "entraram": [5, 0], "sairam": [0, 7], "venda_novos": [50.0, 0.0],
        "venda_perdida": [0.0, 70.0], "venda_total": [500.0, 400.0],
    })

    r = quebra(base, pd.Timestamp("2026-10-01"), "departamento").iloc[0]

    assert (r["entraram"], r["sairam"], r["venda_perdida"]) == (5, 7, 70.0)
    assert r["pct_venda_novos"] == pytest.approx(0.1)


def test_saidas_confirmadas_ficam_3_meses_para_tras():
    assert mes_saidas_confirmadas(pd.Timestamp("2026-10-01")) == pd.Timestamp("2026-07-01")
