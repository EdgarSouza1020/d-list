import os

from app.config import carregar_env


def test_env_define_variaveis_ignora_comentarios_e_aceita_caminho_de_rede(tmp_path, monkeypatch):
    monkeypatch.delenv("D_LIST_TESTE_REDE", raising=False)
    arquivo = tmp_path / ".env"
    caminho = "\\\\servidor\\pasta compartilhada\\relatorios"
    arquivo.write_text(f"# um comentário\n\nD_LIST_TESTE_REDE={caminho}\n", encoding="utf-8")

    carregar_env(arquivo)

    assert os.environ["D_LIST_TESTE_REDE"] == caminho
    monkeypatch.delenv("D_LIST_TESTE_REDE")


def test_env_nao_sobrescreve_variavel_que_ja_existe(tmp_path, monkeypatch):
    monkeypatch.setenv("D_LIST_TESTE_REDE", "do_ambiente")
    arquivo = tmp_path / ".env"
    arquivo.write_text('D_LIST_TESTE_REDE="do_arquivo"\n', encoding="utf-8")

    carregar_env(arquivo)

    assert os.environ["D_LIST_TESTE_REDE"] == "do_ambiente"


def test_env_inexistente_nao_da_erro(tmp_path):
    carregar_env(tmp_path / "nao_existe.env")
