import pandas as pd
import pytest

from app import config
from app.data_io import gravar_parquet
from app.fetch import FetchError
from app.qlik import (
    SKU_COLUNAS, gravar, nome_do_arquivo, tabela_mercado, tabela_periodos, tabela_skus,
    tabela_vendas_mensais,
)


def _classificacao():
    """Dois itens da Rede Top: um sugerido (principal) e um não sugerido."""
    colunas = {coluna: [1, 2] for coluna in SKU_COLUNAS}
    df = pd.DataFrame(colunas)
    df["bandeira"] = "Rede Top"
    df["cod_produto"] = ["10", "20"]
    df["cod_barras"] = ["111", "222"]
    df["chave_sku"] = ["Rede Top|10", "Rede Top|20"]
    df["subgrupo"] = "Whisky"
    df["performance_mercado"] = ["Boa performance no mercado", "Baixa performance no mercado"]
    df["mercado_curva"] = ["A", "C"]
    df["mercado_valor"] = [1234.4, 99.0]
    df["sugerido_dlist"] = [True, False]
    df["produto"] = ["a", "b"]
    df["curva"] = ["C", "A"]
    return df


def test_skus_tem_todas_as_colunas_com_nomes_claros():
    df = _classificacao()

    r = tabela_skus(df)

    for coluna in ("venda_ano_movel", "qtde_ano_movel", "margem_pct_ano_movel", "preco_medio",
                   "var_venda_pct", "var_mercado_pct", "curva_abc", "price_index",
                   "decil_venda_subgrupo", "subgrupo_venda_mediana_mes"):
        assert coluna in r.columns
    assert len(r) == 2


def test_mercado_marca_quem_esta_no_nosso_mix_e_liga_com_skus():
    df = _classificacao()
    mercado = pd.DataFrame({
        "bandeira": "Rede Top", "categoria": "cat", "cod_barras": ["111", "999", "222"],
        "item": ["x", "y", "z"], "periodo": "p", "ranking": [1, 2, 3], "itens_categoria": 3,
        "curva": ["A", "B", "C"], "valor": [30.0, 20.0, 10.0], "unidades": 1.0,
        "preco_medio": 1.0, "crescimento": 0.1, "participacao": 0.5,
    })

    r = tabela_mercado(mercado, df)

    assert list(r["no_nosso_mix"]) == ["sim", "não", "sim"]
    assert list(r["chave_sku"].fillna("-")) == ["Rede Top|10", "-", "Rede Top|20"]
    assert list(r["decil"]) == [4, 7, 10]
    assert "faturamento" in r.columns and "var_mercado_pct" in r.columns


def test_vendas_mensais_ganham_a_chave_para_ligar_com_skus():
    v = pd.DataFrame({"bandeira": ["Rede Top"], "cod_produto": ["10"],
                      "mes_ref": [pd.Timestamp("2026-10-01")], "venda": [1.0], "qtde": [1.0],
                      "margem": [0.1]})

    assert tabela_vendas_mensais(v).loc[0, "chave_sku"] == "Rede Top|10"


def test_periodos_descrevem_o_ano_movel_e_o_mercado():
    r = tabela_periodos(pd.Timestamp("2026-10-01"), "ult 52 sem - até s45 08/11/26").iloc[0]

    assert r["ano_movel"] == "nov/2025 a out/2026"
    assert r["ano_anterior"] == "nov/2024 a out/2025"
    assert r["mercado_periodo"] == "últimas 52 semanas, até a semana 45 (08/11/26)"


def _abas():
    return {
        "skus": pd.DataFrame({"a": [1, 2]}),
        "periodos": pd.DataFrame({"b": [1]}),
        "mercado": pd.DataFrame({"c": [3]}),
    }


def test_gravar_cria_um_parquet_por_tabela_com_a_data_de_geracao(tmp_path):
    destino = tmp_path / "fato_dlist"

    gravar(_abas(), pd.Timestamp("2026-11-23 15:30"), destino)

    assert sorted(p.name for p in destino.iterdir()) == [
        "mercado_2026-11-23.parquet", "periodos_2026-11-23.parquet", "skus_2026-11-23.parquet",
    ]
    skus = pd.read_parquet(destino / "skus_2026-11-23.parquet")
    assert list(skus.columns) == ["data_geracao", "a"]
    assert (skus["data_geracao"] == pd.Timestamp("2026-11-23")).all()  # só a data


def test_gravar_nao_deixa_temporario_nem_arquivo_que_o_qlik_confunda_com_parquet(tmp_path):
    destino = tmp_path / "fato_dlist"

    gravar(_abas(), pd.Timestamp("2026-11-23 08:00"), destino)
    gravar(_abas(), pd.Timestamp("2026-11-23 17:00"), destino)  # de novo no mesmo dia

    assert not list(destino.glob("*.tmp"))
    assert len(list(destino.glob("*.parquet"))) == 3  # os do dia foram substituídos


def test_dias_diferentes_geram_arquivos_diferentes_e_os_antigos_ficam(tmp_path):
    destino = tmp_path / "fato_dlist"

    gravar(_abas(), pd.Timestamp("2026-11-23"), destino)
    gravar(_abas(), pd.Timestamp("2026-11-24"), destino)

    assert (destino / "skus_2026-11-23.parquet").exists()
    assert (destino / "skus_2026-11-24.parquet").exists()
    assert len(list(destino.glob("skus_*.parquet"))) == 2  # o Qlik filtra pelo padrão do nome


def test_nome_do_arquivo_leva_a_data_de_geracao():
    assert nome_do_arquivo("skus", pd.Timestamp("2026-11-23 15:30")) == "skus_2026-11-23.parquet"


def test_gravar_usa_a_pasta_configurada_por_padrao(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "QLIK_DIR", tmp_path / "configurada")

    gravar(_abas(), pd.Timestamp("2026-11-23"))

    assert (tmp_path / "configurada" / "skus_2026-11-23.parquet").exists()


def test_gravar_nao_escreve_nada_se_a_pasta_de_rede_nao_esta_montada(tmp_path, monkeypatch):
    def nao_monta(_ponto):
        raise FetchError("Não consegui montar /mnt/bi/fato_dlist")

    monkeypatch.setattr(config, "QLIK_DIR", tmp_path / "ponto_de_montagem")
    monkeypatch.setattr("app.qlik.ensure_mounted", nao_monta)

    with pytest.raises(SystemExit, match="não está disponível"):
        gravar(_abas(), pd.Timestamp("2026-11-23"))

    assert not (tmp_path / "ponto_de_montagem").exists()


def test_gravar_explica_quando_a_pasta_nao_pode_ser_escrita(tmp_path):
    arquivo = tmp_path / "isto_e_um_arquivo"
    arquivo.write_text("x")

    with pytest.raises(SystemExit, match="Não consegui gravar o arquivo do Qlik"):
        gravar(_abas(), pd.Timestamp("2026-11-23"), arquivo / "fato_dlist")


def test_parquet_e_gravado_de_uma_vez_e_sem_deixar_temporario(tmp_path):
    destino = tmp_path / "resultado.parquet"
    gravar_parquet(pd.DataFrame({"a": [1]}), destino)
    gravar_parquet(pd.DataFrame({"a": [1, 2]}), destino)  # trocar um arquivo que já existe

    assert list(pd.read_parquet(destino)["a"]) == [1, 2]
    assert [p.name for p in tmp_path.iterdir()] == ["resultado.parquet"]
