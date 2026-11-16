import json

import pandas as pd

from app.contacts import assign_managers, attach_emails, load_contacts

CONTATOS = {
    "diretor": ["dir@x.com"],
    "gerentes": {"Ana": "ana@x.com", "Dora": "dora@x.com"},
    "compradores": {"Bia": "bia@x.com", "Carlos": "carlos@x.com"},
    "gerente_do_comprador": {"Sonia": "Dora"},
}


def test_arquivo_ausente_vira_contatos_vazios(tmp_path):
    c = load_contacts(tmp_path / "nao_existe.json")

    assert c["gerentes"] == {} and c["diretor"] == []


def test_le_o_arquivo_e_completa_chaves_que_faltam(tmp_path):
    caminho = tmp_path / "c.json"
    caminho.write_text(json.dumps({"gerentes": {"Ana": "ana@x.com"}}), encoding="utf-8")

    c = load_contacts(caminho)

    assert c["gerentes"] == {"Ana": "ana@x.com"} and c["compradores"] == {}


def test_gerente_sem_informacao_vira_o_gerente_do_comprador():
    df = pd.DataFrame(
        {
            "gerente": ["Sem informação", "Sem informação", "Ana"],
            "comprador": ["Sonia", "Outro", "Bia"],
        }
    )

    r = assign_managers(df, CONTATOS)

    assert list(r["gerente"]) == ["Dora", "Sem informação", "Ana"]
    assert list(df["gerente"]) == ["Sem informação", "Sem informação", "Ana"]  # não altera


def test_emails_e_cc_do_gerente_para_o_comprador_e_lista_de_quem_ficou_sem_email():
    pacotes = [
        {"papel": "diretor", "nome": "Visão geral"},
        {"papel": "gerente", "nome": "Ana"},
        {"papel": "gerente", "nome": "Fulano"},
        {"papel": "comprador", "nome": "Bia", "gerentes": ["Ana", "Dora"]},
        {"papel": "comprador", "nome": "Sem Email", "gerentes": ["Ana"]},
    ]

    sem = attach_emails(pacotes, CONTATOS)

    assert pacotes[0]["email"] == ["dir@x.com"]
    assert pacotes[1]["email"] == ["ana@x.com"]
    assert pacotes[3]["email"] == ["bia@x.com"]
    assert pacotes[3]["cc"] == ["ana@x.com", "dora@x.com"]
    assert sem == ["gerente: Fulano", "comprador: Sem Email"]
