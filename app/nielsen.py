"""Baixa o relatório de mercado do NielsenIQ e o instala como `data/input/export.xlsx`.

Abre o relatório no Chrome (Selenium), entra com o usuário da empresa, usa o menu do botão direito
(Export > Excel Export) e confere que o arquivo baixado é o que a análise sabe ler **antes** de
trocar o `export.xlsx`: se o download vier errado, o arquivo antigo continua valendo.

O usuário e a senha vêm das variáveis `NIELSEN_USUARIO` e `NIELSEN_SENHA` (nunca ficam no código).
Para ver o navegador funcionando (útil ao ajustar), use `D_LIST_NIELSEN_VISIVEL=1`.
"""

# O Selenium só é necessário aqui: importar dentro das funções deixa o resto do projeto (e os
# testes) rodar sem ele instalado.
# pylint: disable=import-outside-toplevel

import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from app import config
from app.data_io import load_data
from app.market import normalize_market

log = logging.getLogger("d-list")

TEMPO_LOGIN = 90  # segundos esperando o relatório aparecer depois do login
TEMPO_RELATORIO = 150  # segundos esperando a tabela do relatório carregar
TEMPO_DOWNLOAD = 300  # segundos esperando o Excel terminar de baixar
# O relatório está pronto quando a tabela aparece; o clique direito é dado em uma célula dela.
CSS_TABELA = "[col-id='col3'], .ag-root-wrapper"
CSS_CELULA = "[col-id='col3'] .ag-group-value, .ag-group-value, .ag-cell"


class NielsenError(RuntimeError):
    """Falha ao baixar ou validar o relatório do Nielsen."""


def credenciais() -> tuple[str, str]:
    usuario, senha = os.environ.get("NIELSEN_USUARIO"), os.environ.get("NIELSEN_SENHA")
    if not usuario or not senha:
        raise NielsenError("Defina NIELSEN_USUARIO e NIELSEN_SENHA (no .env do projeto).")
    return usuario, senha


def esperar_download(pasta: Path, timeout: int = TEMPO_DOWNLOAD) -> Path:
    """Espera aparecer um .xlsx completo na pasta (sem .crdownload e com o tamanho estável)."""
    fim, tamanho_anterior = time.time() + timeout, -1
    while time.time() < fim:
        baixando = list(pasta.glob("*.crdownload"))
        prontos = [p for p in pasta.glob("*.xlsx") if not p.name.startswith("~$")]
        if prontos and not baixando:
            arquivo = max(prontos, key=lambda p: p.stat().st_mtime)
            tamanho = arquivo.stat().st_size
            if tamanho > 0 and tamanho == tamanho_anterior:
                return arquivo
            tamanho_anterior = tamanho
        time.sleep(1)
    raise NielsenError(f"O download do Excel não terminou em {timeout} segundos.")


def validar(arquivo: Path) -> pd.DataFrame:
    """Confere que o Excel é o relatório certo: a análise de mercado consegue ler e tem dados."""
    try:
        mercado = normalize_market(load_data(arquivo))
    except Exception as erro:  # pylint: disable=broad-exception-caught
        raise NielsenError(
            f"O arquivo baixado não é o relatório esperado ({type(erro).__name__}: {erro}). "
            "Confira se o link é o do relatório certo e se o export é o 'Excel Export'.") from erro
    if mercado.empty:
        raise NielsenError("O arquivo baixado está vazio.")
    return mercado


def instalar(baixado: Path, destino: Path | None = None, historico: Path | None = None) -> dict:
    """Valida o arquivo, guarda uma cópia datada no histórico e só então troca o `destino`."""
    destino = destino or config.MERCADO_PATH
    historico = historico or config.MERCADO_HISTORICO_DIR
    mercado = validar(baixado)
    historico.mkdir(parents=True, exist_ok=True)
    shutil.copy2(baixado, historico / f"export_{datetime.now():%Y-%m-%d}.xlsx")
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp")  # não termina em .xlsx
    shutil.copy2(baixado, temporario)
    os.replace(temporario, destino)
    periodos = mercado["periodo"].dropna().astype(str).unique()
    return {"arquivo": str(destino), "linhas": len(mercado),
            "periodo": periodos[0] if len(periodos) else "",
            "baixado_em": datetime.now().isoformat(timespec="minutes")}


# ------------------------------------------------------------------ o navegador

def _abrir_chrome(pasta_download: Path):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opcoes = Options()
    if os.environ.get("D_LIST_NIELSEN_VISIVEL") != "1":
        opcoes.add_argument("--headless=new")
    for argumento in ("--window-size=1920,1080", "--disable-gpu", "--no-sandbox",
                      "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"):
        opcoes.add_argument(argumento)
    opcoes.add_experimental_option("excludeSwitches", ["enable-automation"])
    opcoes.add_experimental_option("useAutomationExtension", False)
    opcoes.add_experimental_option("prefs", {
        "download.default_directory": str(pasta_download),
        "download.prompt_for_download": False, "safebrowsing.enabled": True})
    # o Selenium acha o driver certo sozinho
    navegador = webdriver.Chrome(options=opcoes)  # pylint: disable=not-callable
    navegador.execute_cdp_cmd("Page.setDownloadBehavior", {
        "behavior": "allow", "downloadPath": str(pasta_download)})
    return navegador


def _evidencias(navegador, etiqueta: str) -> None:
    """Guarda uma foto e o HTML da tela para entender o que mudou no site."""
    pasta = config.NIELSEN_DEBUG_DIR
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        navegador.save_screenshot(str(pasta / f"erro_{etiqueta}.png"))
        (pasta / f"erro_{etiqueta}.html").write_text(navegador.page_source, encoding="utf-8")
        log.error("Evidências do erro salvas em %s", pasta)
    except Exception as erro:  # pylint: disable=broad-exception-caught
        log.error("Não consegui salvar as evidências: %s", erro)


def _campo_visivel(navegador, seletores: list, etiqueta: str, timeout: int = 30):
    fim = time.time() + timeout
    while time.time() < fim:
        for por, seletor in seletores:
            for elemento in navegador.find_elements(por, seletor):
                if elemento.is_displayed():
                    return elemento
        time.sleep(0.5)
    _evidencias(navegador, etiqueta)
    raise NielsenError(f"Não achei o campo da tela de login ({etiqueta}): o site mudou ou pede "
                       "uma verificação extra. Veja as evidências em nielsen_debug.")


def _entrar(navegador, usuario: str, senha: str) -> None:
    """Abre o relatório (o site pede o login) e entra com o usuário e a senha."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support import expected_conditions as ec
    from selenium.webdriver.support.ui import WebDriverWait

    navegador.get(config.NIELSEN_URL)
    campo = _campo_visivel(navegador, [
        (By.ID, "username"), (By.ID, "input27"), (By.NAME, "identifier"),
        (By.CSS_SELECTOR, "input[type='text']"), (By.CSS_SELECTOR, "input[type='email']"),
    ], "login_usuario")
    campo.send_keys(usuario + Keys.RETURN)
    campo = _campo_visivel(navegador, [
        (By.ID, "password"), (By.ID, "input52"), (By.NAME, "credentials.passcode"),
        (By.CSS_SELECTOR, "input[type='password']"),
    ], "login_senha")
    campo.send_keys(senha + Keys.RETURN)
    try:
        WebDriverWait(navegador, TEMPO_LOGIN).until(
            ec.presence_of_element_located((By.CSS_SELECTOR, CSS_TABELA)))
    except Exception as erro:  # pylint: disable=broad-exception-caught
        _evidencias(navegador, "login_nao_completou")
        raise NielsenError("O login não completou: usuário ou senha errados, ou o relatório não "
                           "abriu. Veja as evidências em nielsen_debug.") from erro


def _exportar(navegador) -> None:
    """Clique direito em uma célula da tabela > Export > Excel Export."""
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as ec
    from selenium.webdriver.support.ui import WebDriverWait

    try:
        celula = WebDriverWait(navegador, TEMPO_RELATORIO).until(
            ec.visibility_of_element_located((By.CSS_SELECTOR, CSS_CELULA)))
        navegador.execute_script("arguments[0].scrollIntoView({block: 'center'});", celula)
        time.sleep(1)
        acoes = ActionChains(navegador)
        acoes.context_click(celula).perform()
        time.sleep(1)
        menu = WebDriverWait(navegador, 15).until(
            ec.element_to_be_clickable((By.XPATH, "//*[contains(text(), 'Export')]")))
        acoes.move_to_element(menu).perform()
        time.sleep(1)
        WebDriverWait(navegador, 15).until(
            ec.element_to_be_clickable((By.XPATH, "//*[contains(text(), 'Excel Export')]"))
        ).click()
    except Exception as erro:  # pylint: disable=broad-exception-caught
        _evidencias(navegador, "exportar")
        raise NielsenError(f"Não consegui exportar o relatório ({type(erro).__name__}). Veja as "
                           "evidências em nielsen_debug.") from erro


def baixar_mercado() -> dict:
    """Baixa o relatório do Nielsen e o instala como `export.xlsx`. Devolve o resumo."""
    usuario, senha = credenciais()
    pasta = config.NIELSEN_DOWNLOAD_DIR
    shutil.rmtree(pasta, ignore_errors=True)  # nada de arquivo velho confundir o download
    pasta.mkdir(parents=True, exist_ok=True)
    navegador = _abrir_chrome(pasta)
    try:
        log.info("Entrando no NielsenIQ...")
        _entrar(navegador, usuario, senha)
        log.info("Exportando o relatório...")
        _exportar(navegador)
        baixado = esperar_download(pasta)
    finally:
        navegador.quit()
    log.info("Baixado: %s (%s bytes)", baixado.name, baixado.stat().st_size)
    resumo = instalar(baixado)
    shutil.rmtree(pasta, ignore_errors=True)
    return resumo
