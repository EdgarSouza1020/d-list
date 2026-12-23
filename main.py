"""D-LIST: lê vendas, estoque e mercado, aplica a regra e entrega os resultados.

    python main.py                   FAZ TUDO: calcula, gera os relatórios (comprador e
                                     diretoria) e abre a tela
    python main.py --so-calcular     só calcula (agendador)
    python main.py --relatorios      calcula e gera os relatórios, sem abrir a tela (agendador
                                     do dia 10)
    python main.py --sem-calculo     só abre a tela, com o último cálculo (rápido)
    python main.py --sem-calculo --relatorios    gera os relatórios com o último cálculo
    python main.py --acompanhamento  atualiza o acompanhamento diário do estoque dos itens
                                     aprovados (agendador diário)
    python main.py --pendencias      lista quem ainda não respondeu a planilha de aprovação
                                     (agendador semanal)

Os relatórios do mês também criam a planilha de aprovação de cada comprador (comprador e gerente
marcam Aprovar ou Rejeitar). Sem opção, o main.py também atualiza o acompanhamento.

Se as pastas de rede do gestor estiverem configuradas (ver deploy/README.md), traz antes os
arquivos mais novos.
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd

from app import acompanhamento_excel, analise, aprovacao, config, relatorio, stock
from app.fetch import FetchError, fetch_source

RAIZ = Path(__file__).resolve().parent


def plano(sem_calculo: bool, so_calcular: bool, relatorios: bool) -> tuple[bool, bool, bool]:
    """O que fazer, a partir das opções: (calcular, gerar relatórios, abrir a tela).

    Sem nenhuma opção, faz tudo.
    """
    sem_opcao = not (sem_calculo or so_calcular or relatorios)
    calcular = not sem_calculo
    gerar_relatorios = relatorios or sem_opcao
    abrir_tela = sem_opcao or (sem_calculo and not relatorios)
    return calcular, gerar_relatorios, abrir_tela


def _acompanhar() -> None:
    """Acompanhamento do estoque dos itens aprovados (comprador e gerente aprovaram)."""
    decisoes = aprovacao.ler_decisoes()
    pasta = acompanhamento_excel.gerar_todos(decisoes, stock.read_stock())
    if pasta is None:
        print("Nenhum item aprovado ainda: o acompanhamento será gerado quando houver.")
    else:
        print(f"Acompanhamento do estoque gerado em: {pasta}")


def _criar_planilhas_de_aprovacao(resultado: pd.DataFrame) -> None:
    """Uma planilha de aprovação por comprador. As que já existem ficam como estão."""
    feito = aprovacao.gravar_planilhas(resultado, pd.Timestamp.today())
    print(f"Planilhas de aprovação: {len(feito['criadas'])} criadas, "
          f"{len(feito['mantidas'])} já existiam (mantidas, com as respostas).")
    if feito["sem_comprador"]:
        print(f"Atenção: {feito['sem_comprador']} itens sugeridos estão sem comprador no "
              "cadastro e ficaram fora das planilhas de aprovação.")


def _pendencias() -> None:
    """Quem ainda não respondeu a planilha de aprovação: o n8n manda o lembrete."""
    contatos = relatorio.ler_contatos(config.CONTATOS_PATH)
    tabela = aprovacao.pendencias(aprovacao.ler_decisoes(), contatos)
    destino = config.ENVIO_DIR / "pendencias.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(destino, index=False, sep=";", encoding="utf-8-sig")
    print(f"{len(tabela)} pessoas com decisão pendente. Lista em: {destino}")


def _buscar_arquivos(fontes: tuple = ("venda", "estoque")) -> bool:
    try:
        for fonte in fontes:
            for aviso in fetch_source(fonte)["avisos"]:
                logging.warning(aviso)
    except FetchError as erro:
        logging.error("Não consegui buscar os arquivos do gestor: %s", erro)
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="D-LIST: análise de sortimento.")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--sem-calculo", action="store_true",
                       help="não calcula: usa o último cálculo")
    grupo.add_argument("--so-calcular", action="store_true",
                       help="só calcula, sem relatórios e sem a tela")
    grupo.add_argument("--pendencias", action="store_true",
                       help="lista quem ainda não respondeu a planilha de aprovação")
    grupo.add_argument("--acompanhamento", action="store_true",
                       help="só atualiza o acompanhamento diário do estoque dos itens aprovados")
    parser.add_argument("--relatorios", action="store_true",
                        help="gera os relatórios (um por comprador e o da diretoria), sem a tela")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.pendencias:
        _pendencias()
        return 0
    if args.acompanhamento:
        if args.relatorios:
            parser.error("--acompanhamento não se combina com --relatorios")
        if not _buscar_arquivos(("estoque",)):
            return 1
        _acompanhar()
        return 0

    calcular, gerar_relatorios, abrir_tela = plano(
        args.sem_calculo, args.so_calcular, args.relatorios
    )
    if calcular:
        if not _buscar_arquivos():
            return 1
        analise.main()
    if gerar_relatorios:
        resultado = pd.read_parquet(config.RESULT_PATH)
        pasta = relatorio.gerar_todos(resultado)
        print(f"Relatórios gerados em: {pasta}")
        _criar_planilhas_de_aprovacao(resultado)
    if calcular and gerar_relatorios and abrir_tela:  # "faz tudo"
        _acompanhar()
    if not abrir_tela:
        return 0

    print("Abrindo a tela em http://localhost:8501 (Ctrl+C para fechar)...")
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(RAIZ / "streamlit_app.py")], cwd=RAIZ
    )


if __name__ == "__main__":
    sys.exit(main())
