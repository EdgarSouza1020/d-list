import pandas as pd

from app.novos import (
    BOA_SIT, D_LIST_SIT, EM_AVALIACAO_SIT, EM_MATURACAO_SIT, marcar_alertas, marcar_novos,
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
