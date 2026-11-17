"""Lê o Excel do comprador preenchido e grava os pareceres.

Uso: python -m app.import_pareceres caminho\\do\\arquivo.xlsx

Ou entra tudo, ou não entra nada: se alguma linha estiver errada, nada é gravado e todos os
problemas são listados de uma vez, com a aba e a linha. Linhas sem parecer são ignoradas (o
gerente vê esses itens como "Sem parecer").
"""

import sys
from pathlib import Path

from openpyxl import load_workbook

from app import config
from app.decisions import PARECERES, record_parecer
from app.report import BANDEIRAS, COL_CODIGO, COLUNAS_PARECER


def _texto(valor) -> str:
    return "" if valor is None else str(valor).strip()


def read_opinions(caminho: Path) -> tuple[list[dict], list[str]]:
    """Pareceres preenchidos no arquivo e a lista de problemas encontrados."""
    livro = load_workbook(caminho, read_only=True, data_only=True)
    pareceres, erros = [], []
    for bandeira in BANDEIRAS:
        if bandeira not in livro.sheetnames:
            continue
        linhas = livro[bandeira].iter_rows(values_only=True)
        cabecalho = [_texto(c) for c in next(linhas)]
        exigidas = [COL_CODIGO, "Comprador", *COLUNAS_PARECER]
        if any(coluna not in cabecalho for coluna in exigidas):
            erros.append(f"{bandeira}: cabeçalho não reconhecido (a aba foi alterada?)")
            continue
        posicao = {coluna: cabecalho.index(coluna) for coluna in exigidas}

        for numero, linha in enumerate(linhas, start=2):
            rotulo = _texto(linha[posicao[COLUNAS_PARECER[0]]])
            if not rotulo:
                continue
            onde = f"{bandeira}, linha {numero}"
            parecer = rotulo.lower()
            motivo = _texto(linha[posicao[COLUNAS_PARECER[1]]])
            if parecer not in PARECERES:
                erros.append(f"{onde}: parecer \"{rotulo}\" não existe (use De acordo ou Discordo)")
            elif parecer == "discordo" and not motivo:
                erros.append(f"{onde}: discordar exige o Motivo do parecer")
            else:
                pareceres.append(
                    {
                        "bandeira": bandeira,
                        "cod_produto": _texto(linha[posicao[COL_CODIGO]]),
                        "comprador": _texto(linha[posicao["Comprador"]]),
                        "parecer": parecer,
                        "motivo": motivo,
                    }
                )
    return pareceres, erros


def import_opinions(caminho: Path, db_path: Path = config.DECISIONS_DB) -> int:
    """Grava os pareceres do arquivo. Levanta ValueError (sem gravar nada) se houver erros."""
    pareceres, erros = read_opinions(caminho)
    if erros:
        raise ValueError("Nada foi gravado. Corrija:\n- " + "\n- ".join(erros))
    for parecer in pareceres:
        record_parecer(db_path=db_path, **parecer)
    return len(pareceres)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.import_pareceres caminho\\do\\arquivo.xlsx")
    print(f"{import_opinions(Path(sys.argv[1]))} parecer(es) registrado(s).")


if __name__ == "__main__":
    main()
