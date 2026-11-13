import pytest

from app.decisions import load_decisions, record_decision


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
