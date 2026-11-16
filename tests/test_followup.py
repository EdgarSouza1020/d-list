from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from app.followup import (
    item_table,
    nome_da_loja,
    stock_history,
    store_table,
    write_followups,
)

HOJE = pd.Timestamp("2026-11-20")


def _aprovados():
    return pd.DataFrame(
        {
            "bandeira": ["Rede Top", "Rede Top", "Preceiro"],
            "cod_produto": ["1", "2", "3"],
            "produto": ["Item 1", "Item 2", "Item 3"],
            "gerente": ["Ana", "Ana", "Dora"],
            "comprador": ["Bia", "Carlos", "Bia"],
            "decidido_em": ["2026-11-10T09:00:00"] * 3,
            "decidido_por": "Ana",
        }
    )


def _estoque():
    # 007 e 009 são Rede Top; 015 é Preceiro
    return pd.DataFrame(
        {
            "idproduto": ["1", "1", "2", "3", "9"],
            "idunidade": ["007", "009", "007", "015", "007"],
            "estoque": [5.0, 0.0, 10.0, 2.0, 99.0],  # 009 zerou o item 1; item 9 não é aprovado
            "custo_estoque": [2.0, 2.0, 3.0, 10.0, 1.0],
        }
    )


def test_nome_da_loja():
    assert nome_da_loja("007") == "007 - Bela Vista"
    assert nome_da_loja("999") == "999"


def test_por_loja_mostra_quem_ainda_nao_baixou_e_ignora_item_nao_aprovado():
    t = store_table(_estoque(), _aprovados()).set_index("loja")

    assert t.loc["007", "status"] == "Pendente" and t.loc["007", "itens_com_estoque"] == 2
    assert t.loc["007", "valor"] == 5 * 2 + 10 * 3  # o item 9 (não aprovado) não conta
    assert t.loc["009", "status"] == "Baixou"
    assert t.loc["015", "status"] == "Pendente" and t.loc["015", "valor"] == 20
    assert t.loc["011", "status"] == "Baixou"  # loja do Preceiro sem estoque do item 3
    assert t.loc["007", "itens_aprovados"] == 2 and t.loc["015", "itens_aprovados"] == 1


def test_por_item_lista_as_lojas_pendentes_e_o_que_ja_zerou():
    estoque = _estoque()
    estoque.loc[estoque["idproduto"] == "3", "estoque"] = 0.0  # o item 3 zerou

    t = item_table(estoque, _aprovados(), HOJE).set_index("cod_produto")

    assert t.loc["1", "status"] == "Pendente" and t.loc["1", "lojas"] == "007 - Bela Vista"
    assert t.loc["3", "status"] == "Zerado" and t.loc["3", "valor"] == 0
    assert t.loc["1", "dias_desde_aprovacao"] == 10


def _historico(tmp_path):
    pasta = tmp_path / "estoque"
    pasta.mkdir(parents=True)
    for dia, qtd in (("2026-11-18", 20.0), ("2026-11-19", 10.0), ("2026-11-20", 0.0)):
        pd.DataFrame(
            {
                "idproduto": ["1"], "idunidade": ["007"], "estoque": [qtd],
                "custo_estoque": [2.0], "data": [pd.Timestamp(dia)],
            }
        ).to_parquet(pasta / f"{dia}.parquet")
    return tmp_path


def test_evolucao_dia_a_dia_vem_do_historico(tmp_path):
    h = stock_history(_historico(tmp_path), _aprovados())

    por_dia = h.groupby("data")["valor"].sum()
    assert list(por_dia.round(1)) == [40.0, 20.0, 0.0]


def test_pacotes_diretor_gerente_comprador_com_totais_e_lojas_pendentes(tmp_path):
    h = stock_history(_historico(tmp_path / "hist"), _aprovados())

    pacotes = write_followups(_aprovados(), _estoque(), h, tmp_path / "saida", HOJE)

    por_nome = {(p["papel"], p["nome"]): p for p in pacotes}
    assert set(por_nome) == {
        ("diretor", "Visão geral"), ("gerente", "Ana"), ("gerente", "Dora"),
        ("comprador", "Bia"), ("comprador", "Carlos"),
    }
    ana = por_nome[("gerente", "Ana")]
    assert ana["itens_aprovados"] == 2 and ana["itens_com_estoque"] == 2
    assert ana["lojas_pendentes"] == 1 and ana["valor_parado"] == 40.0
    assert por_nome[("comprador", "Bia")]["gerentes"] == ["Ana", "Dora"]
    assert por_nome[("diretor", "Visão geral")]["valor_parado"] == 60.0
    livro = load_workbook(Path(ana["arquivo"]))
    assert livro.sheetnames == ["Resumo", "Por loja", "Por item", "Evolução"]
    textos = [c.value for linha in livro["Resumo"].iter_rows() for c in linha]
    assert "007 - Bela Vista" in textos


def test_sem_itens_aprovados_nao_gera_arquivos(tmp_path):
    vazio = _aprovados().iloc[0:0]

    pacotes = write_followups(vazio, _estoque(), stock_history(tmp_path, vazio), tmp_path)

    assert not pacotes
