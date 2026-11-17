"""Lê o Excel da reunião preenchido e grava as decisões.

Uso: python -m app.import_decisions caminho\\do\\arquivo.xlsx

Ou entra tudo, ou não entra nada: se alguma linha estiver errada, nada é gravado e todos os
problemas são listados de uma vez, com a aba e a linha.
"""

import sys
from pathlib import Path

from openpyxl import load_workbook

from app import config
from app.decisions import STATUS, record_decision
from app.report import BANDEIRAS, COL_CODIGO


def _texto(valor) -> str:
    return "" if valor is None else str(valor).strip()


def read_decisions(caminho: Path) -> tuple[list[dict], list[str]]:
    """Decisões preenchidas no arquivo e a lista de problemas encontrados."""
    livro = load_workbook(caminho, read_only=True, data_only=True)
    decisoes, erros = [], []
    for bandeira in BANDEIRAS:
        if bandeira not in livro.sheetnames:
            continue
        linhas = livro[bandeira].iter_rows(values_only=True)
        cabecalho = [_texto(c) for c in next(linhas)]
        if COL_CODIGO not in cabecalho or "Decisão" not in cabecalho:
            erros.append(f"{bandeira}: cabeçalho não reconhecido (a aba foi alterada?)")
            continue
        posicao = {nome: cabecalho.index(nome) for nome in (COL_CODIGO, "Decisão")}
        posicao["Motivo da decisão"] = cabecalho.index("Motivo da decisão")
        posicao["Responsável"] = cabecalho.index("Responsável")

        for numero, linha in enumerate(linhas, start=2):
            rotulo = _texto(linha[posicao["Decisão"]])
            if not rotulo:
                continue
            onde = f"{bandeira}, linha {numero}"
            status = rotulo.lower() if rotulo.lower() in STATUS else None
            responsavel = _texto(linha[posicao["Responsável"]])
            motivo = _texto(linha[posicao["Motivo da decisão"]])
            if status is None:
                erros.append(f"{onde}: decisão \"{rotulo}\" não existe")
            elif not responsavel:
                erros.append(f"{onde}: informe o Responsável")
            elif status == "recusado" and not motivo:
                erros.append(f"{onde}: recusar exige o Motivo")
            else:
                decisoes.append(
                    {
                        "bandeira": bandeira,
                        "cod_produto": _texto(linha[posicao[COL_CODIGO]]),
                        "status": status,
                        "decidido_por": responsavel,
                        "motivo": motivo,
                    }
                )
    return decisoes, erros


def import_decisions(caminho: Path, db_path: Path = config.DECISIONS_DB) -> int:
    """Grava as decisões do arquivo. Levanta ValueError (sem gravar nada) se houver erros."""
    decisoes, erros = read_decisions(caminho)
    if erros:
        raise ValueError("Nada foi gravado. Corrija:\n- " + "\n- ".join(erros))
    for decisao in decisoes:
        record_decision(db_path=db_path, **decisao)
    return len(decisoes)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m app.import_decisions caminho\\do\\arquivo.xlsx")
    quantidade = import_decisions(Path(sys.argv[1]))
    print(f"{quantidade} decisão(ões) registrada(s).")


if __name__ == "__main__":
    main()
