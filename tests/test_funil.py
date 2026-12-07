import pandas as pd

from app.funil import (
    contagens, etapas_previas, linhas, por_bandeira, resumo_em_frase, tabela, tabela_previa,
)


def _base():
    def item(quadrante, prioridade="", protegido=False, sugerido=False, bandeira="Rede Top"):
        return {"bandeira": bandeira, "quadrante": quadrante, "prioridade": prioridade,
                "protegido_curva_a": protegido, "sugerido_dlist": sugerido}

    return pd.DataFrame(
        [item("estrela")] * 3 + [item("nicho")] * 2 + [item("atencao")]
        + [item("d_list", "normal")] * 2
        + [item("d_list", "alta", sugerido=True)] * 2
        + [item("d_list", "alta", protegido=True)]
        + [item("d_list", "alta")]  # prioridade alta, mas cortado pelo limite do subgrupo
        + [item("em_maturacao")] * 4 + [item("sem_comparaveis", bandeira="Preceiro")] * 5
    )


def test_contagens_fecham_do_total_ate_a_lista():
    c = contagens(_base())

    assert c["total"] == 21
    assert (c["em_maturacao"], c["sem_comparaveis"], c["fora"]) == (4, 5, 9)
    assert c["analisados"] == 12
    assert (c["estrela"], c["nicho"], c["atencao"], c["d_list"]) == (3, 2, 1, 6)
    assert c["estrela"] + c["nicho"] + c["atencao"] + c["d_list"] == c["analisados"]
    assert (c["alta"], c["protegidos"], c["cortados_limite"], c["na_dlist"]) == (4, 1, 1, 2)
    assert c["alta"] == c["protegidos"] + c["cortados_limite"] + c["na_dlist"]


def test_contagens_de_um_conjunto_vazio_sao_zeros():
    c = contagens(_base().iloc[0:0])

    assert c["total"] == 0 and c["analisados"] == 0 and c["na_dlist"] == 0


def test_linhas_seguem_a_ordem_da_analise():
    rotulos = [r for r, _, _ in linhas(contagens(_base()))]

    assert rotulos[0] == "Itens no sortimento ativo"
    assert rotulos[-1] == "Na lista de D-LIST"
    assert [i for _, i, _ in linhas(contagens(_base()))][-1] == 2


def test_tabela_traz_o_percentual_so_dos_itens_analisados():
    t = tabela(contagens(_base()))
    t["etapa"] = t["etapa"].str.strip()
    t = t.set_index("etapa")

    assert t.loc["Itens analisados", "pct"] == 1.0
    assert t.loc["Estrela: vende bem e dá margem", "pct"] == 3 / 12
    assert pd.isna(t.loc["Itens no sortimento ativo", "pct"])
    assert pd.isna(t.loc["Na lista de D-LIST", "pct"])


def test_por_bandeira_conta_cada_bandeira_separada():
    t = por_bandeira(_base()).set_index("bandeira")

    assert t.loc["Preceiro", "total"] == 5 and t.loc["Preceiro", "analisados"] == 0
    assert t.loc["Rede Top", "analisados"] == 12 and t.loc["Rede Top", "na_dlist"] == 2


def test_frase_resume_a_analise():
    frase = resumo_em_frase(contagens(_base()))

    assert frase == ("Foram analisados 12 itens: 3 estrela, 2 nicho, 1 atenção e 6 D-List. "
                     "Destes, 2 seguem para a lista de D-LIST.")


def _vendas(*produtos):
    """Vendas de brinquedo: (bandeira, código) por linha; repetir o código não conta duas vezes."""
    return pd.DataFrame(produtos, columns=["bandeira", "cod_produto"])


def test_etapas_previas_contam_itens_distintos_por_bandeira_em_cada_filtro():
    todos = _vendas(("Rede Top", "1"), ("Rede Top", "1"), ("Rede Top", "2"),
                    ("Rede Top", "3"), ("Preceiro", "1"))
    ativos = _vendas(("Rede Top", "1"), ("Rede Top", "2"), ("Preceiro", "1"))

    previas = etapas_previas([("Todos", todos), ("Ativos", ativos)])

    def valor(bandeira, etapa):
        linha = previas[(previas["bandeira"] == bandeira) & (previas["etapa"] == etapa)]
        return int(linha["itens"].iloc[0])

    assert valor("Rede Top", "Todos") == 3 and valor("Rede Top", "Ativos") == 2
    assert valor("Preceiro", "Todos") == 1 and valor("Preceiro", "Ativos") == 1


def test_tabela_previa_mostra_quantos_sairam_em_cada_etapa():
    previas = etapas_previas([
        ("Todos", _vendas(("Rede Top", "1"), ("Rede Top", "2"), ("Rede Top", "3"),
                          ("Preceiro", "1"))),
        ("Ativos", _vendas(("Rede Top", "1"), ("Preceiro", "1"))),
    ])

    rede = tabela_previa(previas, "Rede Top")
    tudo = tabela_previa(previas)

    assert list(rede["itens"]) == [3, 1] and rede["sairam"].iloc[1] == 2
    assert pd.isna(rede["sairam"].iloc[0])  # a primeira etapa não tem "saíram"
    assert list(tudo["itens"]) == [4, 2] and tudo["sairam"].iloc[1] == 2
