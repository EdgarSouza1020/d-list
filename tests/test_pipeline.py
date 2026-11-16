import json
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from test_dossier import HOJE, _linha, _mercado, _serie
from test_followup import _aprovados, _estoque

from app import config, pipeline
from app.decisions import load_decisions, overdue_items, record_decision, record_round
from app.followup import stock_history
from app.pipeline import build_deliverables, build_followup, build_reminders, run_importar


def _resultado():
    linhas = []
    for cod, venda, gerente, comprador in [
        ("4", 100.0, "Ana", "Bia"), ("2", 300.0, "Ana", "Carlos"), ("3", 200.0, "Dora", "Bia"),
    ]:
        linha = _linha(cod, venda)
        linha.update(gerente=gerente, comprador=comprador, sugerido_dlist=True)
        linhas.append(linha)
    return pd.DataFrame(linhas)


CONTATOS = {
    "diretor": ["dir@x.com"], "gerentes": {"Ana": "ana@x.com"}, "compradores": {"Bia": "bia@x.com"},
    "gerente_do_comprador": {},
}


def _sem_decisoes():
    return pd.DataFrame(columns=["bandeira", "cod_produto", "status"])


def test_entregaveis_dossies_por_bandeira_pacotes_por_papel_e_manifest(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS,
        tmp_path / "d.db",
    )

    assert resumo["status"] == "ok" and resumo["itens_para_decidir"] == 3
    assert resumo["dossies"] == 3
    assert (tmp_path / "dossies" / "Rede Top").is_dir()
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    ana = next(p for p in manifest["pacotes"] if p["papel"] == "gerente" and p["nome"] == "Ana")
    assert ana["itens"] == 2 and len(ana["dossies"]) == 2
    assert all(Path(d).exists() for d in ana["dossies"])
    assert Path(ana["arquivo"]).exists()


def test_importar_devolve_json_de_sucesso(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path / "saida", HOJE, CONTATOS,
        tmp_path / "d.db",
    )
    arquivo = Path(next(p for p in resumo["pacotes"] if p["nome"] == "Ana")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Decisão") + 1, "Aprovado")
    livro.save(arquivo)

    resultado, codigo = run_importar(arquivo)

    assert codigo == 0 and resultado == {"status": "ok", "arquivo": str(arquivo), "decisoes": 1}


def test_importar_com_erro_devolve_a_lista_e_codigo_2(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path / "saida", HOJE, CONTATOS,
        tmp_path / "d.db",
    )
    arquivo = Path(next(p for p in resumo["pacotes"] if p["nome"] == "Ana")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Decisão") + 1, "Recusado")  # recusar exige motivo
    livro.save(arquivo)

    resultado, codigo = run_importar(arquivo)

    assert codigo == 2 and resultado["status"] == "erro_validacao"
    assert "recusar exige o Motivo" in resultado["erros"][0]


def test_cli_importar_imprime_json_na_ultima_linha(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "DECISIONS_DB", tmp_path / "d.db")
    arquivo = tmp_path / "inexistente.xlsx"

    codigo = pipeline.main(["importar", str(arquivo)])

    ultima = capsys.readouterr().out.strip().splitlines()[-1]
    assert codigo == 1 and json.loads(ultima)["status"] == "erro"
    assert load_decisions(tmp_path / "d.db").empty


def test_trava_impede_duas_execucoes_ao_mesmo_tempo(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LOGS_DIR", tmp_path / "logs")
    (tmp_path / ".pipeline.lock").write_text("")

    codigo = pipeline.main(["importar", str(tmp_path / "x.xlsx")])

    saida = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert codigo == 1 and "execução em andamento" in saida["mensagem"]


def test_entregaveis_trazem_email_cc_e_quem_ficou_sem_email(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS,
        tmp_path / "d.db",
    )

    por_nome = {(p["papel"], p["nome"]): p for p in resumo["pacotes"]}
    assert por_nome[("diretor", "Visão geral")]["email"] == ["dir@x.com"]
    assert por_nome[("gerente", "Ana")]["email"] == ["ana@x.com"]
    assert por_nome[("comprador", "Bia")]["email"] == ["bia@x.com"]
    assert por_nome[("comprador", "Bia")]["cc"] == ["ana@x.com"]
    assert resumo["prazo_decisao_dias"] == 7
    assert "comprador: Carlos" in resumo["sem_email"] and "gerente: Dora" in resumo["sem_email"]


def test_entregaveis_registram_a_rodada_para_o_controle_de_prazo(tmp_path):
    db = tmp_path / "d.db"
    build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS, db
    )

    itens = overdue_items(f"{date.today():%Y-%m-%d}", db_path=db)

    assert sorted(itens["cod_produto"]) == ["2", "3", "4"]
    assert not itens["em_atraso"].any()


def test_lembrete_so_para_gerente_com_item_alem_do_prazo(tmp_path):
    db = tmp_path / "d.db"
    itens = pd.DataFrame(
        {"bandeira": "Rede Top", "cod_produto": ["1", "2", "3"],
         "produto": ["A", "B", "C"], "gerente": ["Ana", "Ana", "Dora"],
         "comprador": ["Bia", "Bia", "Carlos"]}
    )
    record_round(itens, "2026-11-01", db)
    record_decision("Rede Top", "2", "aprovado", "Ana", db_path=db)
    record_round(itens[itens["cod_produto"] == "3"], "2026-11-12", db)  # ainda no prazo

    r = build_reminders("2026-11-16", CONTATOS, db)

    assert [l["gerente"] for l in r["lembretes"]] == ["Ana"]
    ana = r["lembretes"][0]
    assert ana["itens_em_atraso"] == 1 and ana["dias_max_em_aberto"] == 15
    assert ana["email"] == ["ana@x.com"] and ana["cc"] == ["bia@x.com"]
    assert r["itens_no_prazo"] == 1


def test_acompanhamento_diario_gera_pacotes_com_email_e_manifest(tmp_path):
    h = stock_history(tmp_path / "hist", _aprovados())

    r = build_followup(
        _estoque(), _aprovados(), h, tmp_path / "ac", CONTATOS, pd.Timestamp("2026-11-20")
    )

    por_nome = {(p["papel"], p["nome"]): p for p in r["pacotes"]}
    assert r["itens_aprovados"] == 3 and por_nome[("gerente", "Ana")]["email"] == ["ana@x.com"]
    assert por_nome[("diretor", "Visão geral")]["lojas_pendentes"] == 2
    assert (tmp_path / "ac" / "manifest.json").exists()


def test_acompanhamento_sem_aprovados_nao_gera_nada(tmp_path):
    vazio = _aprovados().iloc[0:0]

    r = build_followup(_estoque(), vazio, stock_history(tmp_path, vazio), tmp_path / "ac", CONTATOS)

    assert not r["pacotes"]
    assert not (tmp_path / "ac" / "manifest.json").exists()
