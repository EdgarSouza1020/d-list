import pandas as pd
import pytest

from app.decisions import (
    load_decisions,
    mark_sent_to_manager,
    overdue_items,
    overdue_opinions,
    record_decision,
    record_parecer,
    record_round,
    round_opinions,
)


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


def test_lembretes_so_depois_do_prazo_contado_do_envio_ao_gerente(tmp_path):
    db = tmp_path / "d.db"
    itens = _itens("1", "2", "3")
    record_round(itens, "2026-11-01", db_path=db)
    mark_sent_to_manager(itens, "2026-11-04", db)  # o gerente recebeu o consolidado em 04/11
    record_decision("Rede Top", "2", "aprovado", "Ana", db_path=db)  # decidiu: sai da lista

    antes = overdue_items("2026-11-11", db_path=db)  # 7 dias com o gerente: ainda no prazo
    depois = overdue_items("2026-11-12", db_path=db)  # 8 dias: passou do prazo

    assert sorted(antes["cod_produto"]) == ["1", "3"] and not antes["em_atraso"].any()
    assert sorted(depois["cod_produto"]) == ["1", "3"] and depois["em_atraso"].all()
    assert list(depois["dias_em_aberto"]) == [8, 8]


def test_item_que_ainda_nao_foi_para_o_gerente_nao_entra_nos_atrasos_dele(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1"), "2026-11-01", db_path=db)

    assert overdue_items("2026-12-01", db_path=db).empty


def test_registrar_a_mesma_rodada_duas_vezes_nao_duplica(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1"), "2026-11-01", db_path=db)
    record_round(_itens("1"), "2026-11-01", db_path=db)
    mark_sent_to_manager(_itens("1"), "2026-11-01", db)

    assert len(overdue_items("2026-11-02", db_path=db)) == 1


def test_item_adiado_e_reenviado_conta_o_prazo_do_envio_mais_recente(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1"), "2026-10-01", db_path=db)
    mark_sent_to_manager(_itens("1"), "2026-10-04", db)
    record_decision("Rede Top", "1", "adiado", "Ana", db_path=db)
    record_round(_itens("1"), "2099-01-01", db_path=db)  # reenviado em outra rodada
    mark_sent_to_manager(_itens("1"), "2099-01-04", db)

    r = overdue_items("2099-01-06", db_path=db)

    assert list(r["enviada_em"]) == ["2099-01-01"] and list(r["dias_em_aberto"]) == [2]


def test_parecer_do_comprador_e_validado_e_so_vale_o_da_rodada_atual(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1", "2"), "2026-11-01", db_path=db)
    record_parecer("Rede Top", "1", "Bia", "de acordo", db_path=db)
    record_parecer("Rede Top", "2", "Bia", "discordo", "sazonal", db_path=db)

    r = round_opinions(db).set_index("cod_produto")

    assert r.loc["1", "parecer"] == "de acordo" and r.loc["2", "motivo"] == "sazonal"
    with pytest.raises(ValueError, match="exige o motivo"):
        record_parecer("Rede Top", "1", "Bia", "discordo", " ", db_path=db)
    with pytest.raises(ValueError, match="inválido"):
        record_parecer("Rede Top", "1", "Bia", "talvez", db_path=db)
    record_round(_itens("1", "2"), "2099-01-01", db_path=db)  # nova rodada: pareceres antigos
    assert round_opinions(db).empty  # não valem mais


def test_compradores_atrasados_so_antes_de_o_item_ir_para_o_gerente(tmp_path):
    db = tmp_path / "d.db"
    record_round(_itens("1", "2", "3"), "2026-11-01", db_path=db)
    record_parecer("Rede Top", "2", "Bia", "de acordo", db_path=db)
    mark_sent_to_manager(_itens("3"), "2026-11-04", db)

    r = overdue_opinions("2026-11-05", 3, db)

    assert list(r["cod_produto"]) == ["1"] and bool(r["em_atraso"].iloc[0])
