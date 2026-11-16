import pandas as pd
import pytest

from app.decisions import load_decisions, overdue_items, record_decision, record_round


def test_decisao_e_gravada_e_a_ultima_vale(tmp_path):
    db = tmp_path / "d.db"
    record_decision("Rede Top", "10", "recusado", "Ana", "sazonal", db_path=db)
    record_decision("Rede Top", "10", "aprovado", "Bia", db_path=db)
    record_decision("Preceiro", "10", "adiado", "Ana", db_path=db)

    r = load_decisions(db).set_index(["bandeira", "cod_produto"])

    assert len(r) == 2
    assert r.loc[("Rede Top", "10"), "status"] == "aprovado"
    assert r.loc[("Rede Top", "10"), "decidido_por"] == "Bia"


def test_status_invalido_e_decisor_vazio_sao_recusados(tmp_path):
    db = tmp_path / "d.db"
    with pytest.raises(ValueError):
        record_decision("Rede Top", "1", "talvez", "Ana", db_path=db)
    with pytest.raises(ValueError):
        record_decision("Rede Top", "1", "aprovado", "  ", db_path=db)


def test_sem_decisoes_devolve_tabela_vazia_com_colunas(tmp_path):
    r = load_decisions(tmp_path / "x.db")

    assert r.empty and "status" in r.columns


def _itens(*cods):
    return pd.DataFrame(
        {
            "bandeira": "Rede Top", "cod_produto": list(cods),
            "produto": [f"Produto {c}" for c in cods], "gerente": "Ana", "comprador": "Bia",
        }
    )


def test_lembretes_so_depois_do_prazo_e_so_de_quem_nao_decidiu(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1", "2", "3"), "2026-11-01", db_path=db)
    record_decision("Rede Top", "2", "aprovado", "Ana", db_path=db)  # decidiu: sai da lista

    antes = overdue_items("2026-11-08", db_path=db)  # 7 dias: ainda no prazo
    depois = overdue_items("2026-11-09", db_path=db)  # 8 dias: passou do prazo

    assert sorted(antes["cod_produto"]) == ["1", "3"] and not antes["em_atraso"].any()
    assert sorted(depois["cod_produto"]) == ["1", "3"] and depois["em_atraso"].all()
    assert list(depois["dias_em_aberto"]) == [8, 8]


def test_registrar_a_mesma_rodada_duas_vezes_nao_duplica(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1"), "2026-11-01", db_path=db)
    record_round(_itens("1"), "2026-11-01", db_path=db)

    assert len(overdue_items("2026-11-02", db_path=db)) == 1


def test_item_adiado_e_reenviado_conta_o_prazo_do_envio_mais_recente(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1"), "2026-10-01", db_path=db)
    record_decision("Rede Top", "1", "adiado", "Ana", db_path=db)
    record_round(_itens("1"), "2099-01-01", db_path=db)  # reenviado em outra rodada

    r = overdue_items("2099-01-03", db_path=db)

    assert list(r["enviada_em"]) == ["2099-01-01"] and list(r["dias_em_aberto"]) == [2]
