import json
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from test_dossier import HOJE, _linha, _mercado, _serie
from test_followup import _aprovados, _estoque

from app import config, pipeline
from app.decisions import (
    load_decisions,
    mark_sent_to_manager,
    overdue_items,
    overdue_opinions,
    record_decision,
    record_round,
)
from app.followup import stock_history
from app.import_decisions import import_decisions
from app.import_pareceres import import_opinions
from app.pipeline import (
    build_consolidation,
    build_deliverables,
    build_followup,
    build_reminders,
    run_importar,
    run_parecer,
)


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


def _fluxo_ate_o_gerente(tmp_path, pareceres=None):
    """D0 (compradores) -> pareceres devolvidos -> consolidação (gerentes). Devolve os resumos
    e o caminho do banco."""
    db = tmp_path / "d.db"
    d0 = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path / "d0", HOJE, CONTATOS, db
    )
    for caminho, aba, linha, parecer, motivo in pareceres or []:
        arquivo = Path(next(p for p in d0["pacotes"] if p["nome"] == caminho)["arquivo"])
        livro = load_workbook(arquivo)
        ws = livro[aba]
        cab = [c.value for c in ws[1]]
        ws.cell(linha, cab.index("Parecer do comprador") + 1, parecer)
        ws.cell(linha, cab.index("Motivo do parecer") + 1, motivo)
        livro.save(arquivo)
        resultado, codigo = run_parecer_com_db(arquivo, db)
        assert codigo == 0, resultado
    consolidado = build_consolidation(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path / "d3", HOJE, CONTATOS, db
    )
    return d0, consolidado, db


def run_parecer_com_db(arquivo, db):
    pareceres = import_opinions(arquivo, db_path=db)
    return {"status": "ok", "pareceres": pareceres}, 0


def test_d0_gera_dossies_e_arquivos_do_diretor_e_dos_compradores_nao_dos_gerentes(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS,
        tmp_path / "d.db",
    )

    assert resumo["status"] == "ok" and resumo["itens_para_decidir"] == 3
    assert resumo["dossies"] == 3
    assert (tmp_path / "dossies" / "Rede Top").is_dir()
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert {p["papel"] for p in manifest["pacotes"]} == {"diretor", "comprador"}
    bia = next(p for p in manifest["pacotes"] if p["nome"] == "Bia")
    assert bia["itens"] == 2 and len(bia["dossies"]) == 2
    assert all(Path(d).exists() for d in bia["dossies"])


def test_d0_avisa_os_gerentes_sem_mandar_arquivo(tmp_path):
    resumo = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS,
        tmp_path / "d.db",
    )

    avisos = {a["gerente"]: a for a in resumo["avisos_gerentes"]}
    assert avisos["Ana"]["itens"] == 2 and avisos["Ana"]["email"] == ["ana@x.com"]
    assert avisos["Ana"]["consolidado_em_dias"] == 3
    assert avisos["Dora"]["email"] == [] and "gerente: Dora" in resumo["sem_email"]


def test_consolidacao_junta_os_pareceres_em_um_arquivo_por_gerente(tmp_path):
    pareceres = [
        ("Bia", "Rede Top", 2, "De acordo", None),  # a Bia tem 2 itens (um é da Dora)
        ("Bia", "Rede Top", 3, "De acordo", None),
        ("Carlos", "Rede Top", 2, "Discordo", "item sazonal"),
    ]
    d0, consolidado, _ = _fluxo_ate_o_gerente(tmp_path, pareceres)

    assert {p["papel"] for p in consolidado["pacotes"]} == {"gerente"}
    ana = next(p for p in consolidado["pacotes"] if p["nome"] == "Ana")
    ws = load_workbook(ana["arquivo"])["Rede Top"]
    cab = [c.value for c in ws[1]]
    valores = {ws.cell(r, cab.index("Parecer do comprador") + 1).value for r in (2, 3)}
    assert valores == {"De acordo", "Discordo"} and "Decisão" in cab
    assert consolidado["pareceres_discordo"] == 1 and consolidado["pareceres_de_acordo"] == 2
    assert consolidado["itens_sem_parecer"] == 0
    assert len(ana["dossies"]) == 2 and ana["email"] == ["ana@x.com"]
    assert d0["status"] == "ok"


def test_consolidacao_nao_espera_quem_nao_deu_parecer_e_lista_quem_faltou(tmp_path):
    _, consolidado, _ = _fluxo_ate_o_gerente(tmp_path, [])

    assert consolidado["itens_sem_parecer"] == 3
    assert consolidado["compradores_sem_parecer"] == {"Bia": 2, "Carlos": 1}
    assert len(consolidado["pacotes"]) == 2  # Ana e Dora recebem mesmo assim


def test_prazo_do_gerente_comeca_na_consolidacao(tmp_path):
    _, _, db = _fluxo_ate_o_gerente(tmp_path, [])

    hoje = f"{date.today():%Y-%m-%d}"
    assert not overdue_items(hoje, db_path=db).empty
    assert not overdue_items(hoje, db_path=db)["em_atraso"].any()
    assert overdue_opinions(hoje, 3, db).empty  # já foram para o gerente


def test_importar_decisao_do_gerente_depois_da_consolidacao(tmp_path):
    _, consolidado, db = _fluxo_ate_o_gerente(tmp_path, [])
    arquivo = Path(next(p for p in consolidado["pacotes"] if p["nome"] == "Ana")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Decisão") + 1, "Aprovado")
    livro.save(arquivo)

    quantidade = import_decisions(arquivo, db_path=db)

    assert quantidade == 1 and load_decisions(db).iloc[0]["decidido_por"] == "Ana"


def test_importar_devolve_json_de_sucesso(tmp_path):
    _, consolidado, _ = _fluxo_ate_o_gerente(tmp_path, [])
    arquivo = Path(next(p for p in consolidado["pacotes"] if p["nome"] == "Ana")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Decisão") + 1, "Aprovado")
    livro.save(arquivo)

    resultado, codigo = run_importar(arquivo)

    assert codigo == 0 and resultado == {"status": "ok", "arquivo": str(arquivo), "decisoes": 1}


def test_importar_com_erro_devolve_a_lista_e_codigo_2(tmp_path):
    _, consolidado, _ = _fluxo_ate_o_gerente(tmp_path, [])
    arquivo = Path(next(p for p in consolidado["pacotes"] if p["nome"] == "Ana")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Decisão") + 1, "Recusado")  # recusar exige motivo
    livro.save(arquivo)

    resultado, codigo = run_importar(arquivo)

    assert codigo == 2 and resultado["status"] == "erro_validacao"
    assert "recusar exige o Motivo" in resultado["erros"][0]


def test_parecer_com_erro_devolve_a_lista_e_codigo_2(tmp_path):
    d0 = build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS,
        tmp_path / "d.db",
    )
    arquivo = Path(next(p for p in d0["pacotes"] if p["nome"] == "Bia")["arquivo"])
    livro = load_workbook(arquivo)
    ws = livro["Rede Top"]
    cab = [c.value for c in ws[1]]
    ws.cell(2, cab.index("Parecer do comprador") + 1, "Discordo")  # sem motivo

    livro.save(arquivo)
    resultado, codigo = run_parecer(arquivo)

    assert codigo == 2 and "discordar exige o Motivo" in resultado["erros"][0]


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
    assert por_nome[("comprador", "Bia")]["email"] == ["bia@x.com"]
    assert por_nome[("comprador", "Bia")]["cc"] == ["ana@x.com"]
    assert resumo["prazo_decisao_dias"] == 7 and resumo["prazo_parecer_dias"] == 3
    assert "comprador: Carlos" in resumo["sem_email"] and "gerente: Dora" in resumo["sem_email"]


def test_entregaveis_registram_a_rodada_para_o_controle_de_prazo(tmp_path):
    db = tmp_path / "d.db"
    build_deliverables(
        _resultado(), _serie(), _mercado(), _sem_decisoes(), tmp_path, HOJE, CONTATOS, db
    )

    itens = overdue_opinions(f"{date.today():%Y-%m-%d}", 3, db)

    assert sorted(itens["cod_produto"]) == ["2", "3", "4"]  # aguardando o parecer dos compradores
    assert not itens["em_atraso"].any()
    assert overdue_items(f"{date.today():%Y-%m-%d}", db_path=db).empty  # ainda não foi ao gerente


def test_lembrete_so_para_gerente_com_item_alem_do_prazo(tmp_path):
    db = tmp_path / "d.db"
    itens = pd.DataFrame(
        {"bandeira": "Rede Top", "cod_produto": ["1", "2", "3"],
         "produto": ["A", "B", "C"], "gerente": ["Ana", "Ana", "Dora"],
         "comprador": ["Bia", "Bia", "Carlos"]}
    )
    record_round(itens, "2026-11-01", db)
    mark_sent_to_manager(itens, "2026-11-01", db)
    record_decision("Rede Top", "2", "aprovado", "Ana", db_path=db)
    recente = itens[itens["cod_produto"] == "3"]
    record_round(recente, "2026-11-12", db)  # ainda no prazo
    mark_sent_to_manager(recente, "2026-11-12", db)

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


def test_lembrete_ao_comprador_que_passou_do_prazo_de_parecer(tmp_path):
    db = tmp_path / "d.db"
    itens = pd.DataFrame(
        {"bandeira": "Rede Top", "cod_produto": ["1", "2"], "produto": ["A", "B"],
         "gerente": "Ana", "comprador": ["Bia", "Carlos"]}
    )
    record_round(itens, "2026-11-10", db)

    r = build_reminders("2026-11-14", CONTATOS, db)  # 4 dias: passou dos 3 dias de parecer

    nomes = {l["comprador"]: l for l in r["lembretes_compradores"]}
    assert set(nomes) == {"Bia", "Carlos"} and not r["lembretes"]
    assert nomes["Bia"]["email"] == ["bia@x.com"] and nomes["Bia"]["cc"] == ["ana@x.com"]
    assert "comprador: Carlos" in r["sem_email"]
    assert not build_reminders("2026-11-12", CONTATOS, db)["lembretes_compradores"]  # no prazo
