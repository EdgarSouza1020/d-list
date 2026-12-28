"""Os Excel do acompanhamento diário do estoque (comprador, gerente e diretoria) e a rotina que
gera todos. Os números vêm de `app/acompanhamento.py`; o desenho reaproveita o dos relatórios."""

from pathlib import Path

import pandas as pd
import xlsxwriter

from app import acompanhamento as acomp
from app import aprovacao, config
from app.formato import nome_seguro
from app.relatorio import SEM_COMPRADOR
from app.relatorio_excel import (
    AZUL, AZUL_ESCURO, DOURADO, VERMELHO, cartao, formatos, pagina, tabela_pequena, valor,
)

COR_SITUACAO = {acomp.BLOQUEAR_AGORA: "#FF9C9C", acomp.FALTA_BLOQUEAR: "#FFEB9C",
                acomp.BLOQUEADO_COM_ESTOQUE: "#FCE4D6", acomp.ENCERRADO: "#C6EFCE"}
COMO_LER = [
    ("O que é", "Acompanha, loja a loja, os itens que o comprador E o gerente aprovaram para a "
     "D-LIST. Atualiza todo dia com o estoque do gestor."),
    ("Regra", "Item aprovado para a D-LIST deve ser bloqueado em TODAS as lojas. É só assim "
     "que ele deixa de aparecer nos relatórios mensais."),
    ("Ativo sem estoque: bloquear agora", "OBRIGATÓRIO: o item está ativo na loja e não há mais "
     "estoque. Não há motivo para manter ativo: bloqueie hoje. É o que o e-mail diário cobra."),
    ("Ativo com estoque: falta bloquear", "O item foi aprovado e ainda tem estoque na loja: pode "
     "terminar de vender, mas bloqueie assim que o estoque zerar."),
    ("Bloqueado com estoque", "Já bloqueado, mas ainda sobra estoque na loja (precisa escoar, "
     "devolver ou transferir)."),
    ("Bloqueado sem estoque", "Bloqueado e sem estoque: o item já saiu dessa loja."),
    ("Aba Concluídos", "Itens bloqueados e sem estoque em TODAS as lojas. Saem das abas Por item "
     "e Por loja e ficam aqui como histórico: não pedem mais nenhuma ação."),
    ("Estoque inicial e variação", "O estoque inicial é o da primeira vez que o item entrou "
     "neste acompanhamento. A variação é o estoque de hoje menos o inicial (negativo = estoque "
     "diminuiu)."),
    ("Valor", "Estoque em unidades x custo unitário da loja."),
]

COLUNAS_ITEM = [
    ("Bandeira", "bandeira", "txt", 11), ("Código", "cod_produto", "txt", 10),
    ("Produto", "produto", "txt", 44), ("Subgrupo", "subgrupo", "txt", 24),
    ("Comprador", "comprador", "txt", 22), ("Gerente", "gerente", "txt", 22),
    ("Lojas", "lojas", "int", 8),
    ("Ativas sem estoque: bloquear agora", "bloquear_agora", "int", 14),
    ("Lojas para bloquear agora", "lojas_bloquear", "txt", 30),
    ("Ativas com estoque: falta bloquear", "falta", "int", 14),
    ("Bloqueadas com estoque", "com_estoque", "int", 12),
    ("Bloqueadas sem estoque", "encerradas", "int", 12),
    ("Estoque inicial (un.)", "estoque_inicial", "int", 12), ("Estoque hoje (un.)", "estoque",
                                                              "int", 12),
    ("Variação (un.)", "variacao", "int", 11), ("Estoque hoje (R$ a custo)", "valor", "brl", 14),
]
COLUNAS_CONCLUIDO = [
    ("Bandeira", "bandeira", "txt", 11), ("Código", "cod_produto", "txt", 10),
    ("Produto", "produto", "txt", 44), ("Subgrupo", "subgrupo", "txt", 24),
    ("Comprador", "comprador", "txt", 22), ("Gerente", "gerente", "txt", 22),
    ("Lojas bloqueadas sem estoque", "encerradas", "int", 14),
    ("Estoque inicial (un.)", "estoque_inicial", "int", 12),
]
COLUNAS_LOJA = [
    ("Bandeira", "bandeira", "txt", 11), ("Loja", "loja", "centro", 7),
    ("Código", "cod_produto", "txt", 10), ("Produto", "produto", "txt", 44),
    ("Comprador", "comprador", "txt", 22), ("Situação", "situacao", "txt", 24),
    ("Status", "status", "txt", 11), ("Estoque inicial (un.)", "estoque_inicial", "int", 12),
    ("Estoque hoje (un.)", "estoque", "int", 12), ("Variação (un.)", "variacao", "int", 11),
    ("Custo unitário (R$)", "custo_estoque", "dec1", 12),
    ("Estoque hoje (R$ a custo)", "valor", "brl", 14),
]
COLUNAS_RESUMO = [("Itens", "itens", "int"), ("Bloquear agora", "bloquear_agora", "int"),
                  ("Ativas com estoque", "falta", "int"),
                  ("Bloqueadas com estoque", "com_estoque", "int"),
                  ("Estoque (un.)", "estoque", "int"), ("Estoque (R$)", "valor", "brl")]
COLUNAS_ANDAMENTO = [
    ("Itens sugeridos", "itens", "int"), ("Comprador respondeu", "resp_comprador", "int"),
    ("Gerente respondeu", "resp_gerente", "int"), ("Aprovados", "aprovados", "int"),
    ("Rejeitados", "rejeitados", "int"), ("Pendentes", "pendentes", "int")]


def _aba_tabela(livro, f: dict, nome: str, tabela: pd.DataFrame, colunas: list) -> None:
    ws = livro.add_worksheet(nome)
    pagina(ws, repetir_linha=0)
    ws.set_row(0, 44)
    for col, (titulo, campo, formato, largura) in enumerate(colunas):
        ws.set_column(col, col, largura)
        ws.write(0, col, titulo, f["cab"])
        for linha, dado in enumerate(tabela[campo], start=1):
            valor(ws, linha, col, dado, f[formato])
    if len(tabela):
        ws.autofilter(0, 0, len(tabela), len(colunas) - 1)
        ws.freeze_panes(1, 3)
        campos = [c[1] for c in colunas]
        if "situacao" in campos:
            col = campos.index("situacao")
            for situacao, cor in COR_SITUACAO.items():
                ws.conditional_format(1, col, len(tabela), col, {
                    "type": "cell", "criteria": "==", "value": f'"{situacao}"',
                    "format": livro.add_format({"bg_color": cor})})


def _resumo(livro, f: dict, lojas: pd.DataFrame, titulo: str, subtitulo: str,
            grupo: tuple | None) -> None:
    ws = livro.add_worksheet("Resumo")
    pagina(ws, uma_pagina=True)
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 44)
    ws.set_column(1, 7, 15)
    ws.set_row(0, 38)
    ws.set_row(1, 22)
    ws.merge_range(0, 0, 0, 7, titulo, f["titulo"])
    ws.merge_range(1, 0, 1, 7, subtitulo, f["subtitulo"])
    itens = acomp.por_item(lojas)
    for linha in (3, 4):
        ws.set_row(linha, 26)
    for (texto, rotulo, cor), col in zip([
        (f"{len(itens):,}".replace(",", "."), "itens aprovados", AZUL),
        (f"{int(itens['bloquear_agora'].sum()):,}".replace(",", "."),
         "lojas ativas sem estoque: bloquear agora", VERMELHO),
        (f"{int(itens['falta'].sum()):,}".replace(",", "."), "lojas ativas ainda com estoque",
         DOURADO),
        (f"R$ {itens['valor'].sum():,.0f}".replace(",", "."), "estoque a custo nas lojas",
         AZUL_ESCURO),
    ], (0, 2, 4, 6)):
        cartao(livro, ws, (3, col), texto, rotulo, cor)
    linha = 8
    pontos = acomp.principais_pontos(lojas)
    if pontos:
        ws.write(linha, 0, "Principais pontos de hoje", f["secao"])
        for texto in pontos:
            linha += 1
            ws.set_row(linha, 32)
            ws.merge_range(linha, 0, linha, 7, texto, f["texto"])
        linha += 2
    blocos = [("Por bandeira", "Bandeira", acomp.resumo_por(lojas, "bandeira"), "bandeira")]
    if grupo:
        rotulo, campo = grupo
        blocos.append((f"Por {rotulo.lower()}", rotulo, acomp.resumo_por(lojas, campo), campo))
    for secao, rotulo, tabela, campo in blocos:
        ws.write(linha, 0, secao, f["secao"])
        linha = tabela_pequena(ws, f, (linha + 1, 0), tabela,
                               [(rotulo, campo, "txt")] + COLUNAS_RESUMO) + 1
    ws.write(linha, 0, "Itens que pedem ação (bloquear agora, ou ainda ativos / com estoque)",
             f["secao"])
    pedem = itens[(itens["bloquear_agora"] > 0) | (itens["falta"] > 0)
                  | (itens["com_estoque"] > 0)].head(15)
    if pedem.empty:
        ws.write(linha + 1, 0, "Nenhum item pede ação hoje.", f["aviso"])
        return
    tabela_pequena(ws, f, (linha + 1, 0), pedem, [
        ("Produto", "produto", "txt"), ("Bandeira", "bandeira", "txt"),
        ("Bloquear agora", "bloquear_agora", "int"), ("Ativas com estoque", "falta", "int"),
        ("Bloqueadas com estoque", "com_estoque", "int"), ("Estoque (R$)", "valor", "brl")])


def _aba_como_ler(livro, f: dict) -> None:
    ws = livro.add_worksheet("Como ler")
    pagina(ws)
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 30)
    ws.set_column(1, 1, 110)
    for i, (rotulo, texto) in enumerate(COMO_LER):
        ws.set_row(i, 32)
        ws.write(i, 0, rotulo, f["negrito"])
        ws.write(i, 1, texto, f["texto"])


def escrever(arquivo: Path, titulo: str, subtitulo: str, lojas: pd.DataFrame,
             grupo: tuple | None = None, andamento: pd.DataFrame | None = None) -> None:
    """Um Excel do acompanhamento. `grupo` = (rótulo, coluna) para o resumo por comprador ou
    gerente; `andamento` traz quem já respondeu a planilha de aprovação."""
    temporario = arquivo.with_name(f"temp_{arquivo.name}")
    livro = xlsxwriter.Workbook(temporario)
    f = formatos(livro)
    _resumo(livro, f, lojas, titulo, subtitulo, grupo)
    # O que já terminou sai de "Por item" e "Por loja" e fica só em "Concluídos"
    pronto = acomp.item_concluido(lojas)
    _aba_tabela(livro, f, "Por item", acomp.por_item(lojas[~pronto]), COLUNAS_ITEM)
    _aba_tabela(livro, f, "Por loja", lojas[~pronto].reset_index(drop=True), COLUNAS_LOJA)
    _aba_tabela(livro, f, "Concluídos", acomp.por_item(lojas[pronto]), COLUNAS_CONCLUIDO)
    if andamento is not None:
        _aba_tabela(livro, f, "Aprovações", andamento, [
            (andamento.columns[0].capitalize(), andamento.columns[0], "txt", 28)
        ] + [(t, c, fmt, 14) for t, c, fmt in COLUNAS_ANDAMENTO])
    _aba_como_ler(livro, f)
    livro.close()
    temporario.replace(arquivo)


def _gravar(arquivo: Path, *args, **kwargs) -> bool:
    try:
        escrever(arquivo, *args, **kwargs)
    except PermissionError:
        arquivo.with_name(f"temp_{arquivo.name}").unlink(missing_ok=True)
        print(f"Aviso: {arquivo.name} está aberto no Excel e não foi atualizado.")
        return False
    return True


def calcular_lojas(decisoes: pd.DataFrame, estoque: pd.DataFrame) -> pd.DataFrame | None:
    """Uma linha por item aprovado e loja, com a situação e a variação desde a primeira foto.
    Guarda a foto de hoje no histórico. Devolve None se ainda não há item aprovado."""
    aprovados = aprovacao.aprovados(decisoes)
    if aprovados.empty:
        return None
    lojas = acomp.por_loja(aprovados, estoque)
    return acomp.com_variacao(lojas, acomp.atualizar_historico(lojas))


def gerar_todos(decisoes: pd.DataFrame, estoque: pd.DataFrame, pasta: Path | None = None,
                lojas: pd.DataFrame | None = None) -> Path | None:
    """Gera o acompanhamento de cada comprador, de cada gerente e o da diretoria, a partir da
    planilha de aprovação e do estoque do dia. Devolve a pasta (ou None sem itens aprovados).
    `lojas` já calculadas (calcular_lojas) evitam refazer a conta.

    Os nomes dos arquivos não levam data: o de hoje substitui o de ontem, e o comprador sempre
    abre o mesmo arquivo."""
    if lojas is None:
        lojas = calcular_lojas(decisoes, estoque)
    if lojas is None:
        return None
    pasta = Path(pasta or config.ACOMPANHAMENTO_DIR)
    pasta.mkdir(parents=True, exist_ok=True)
    posicao = f"Posição de {lojas['data'].max():%d/%m/%Y}"

    for campo, rotulo, grupo in (("comprador", "Comprador", None),
                                 ("gerente", "Gerente", ("Comprador", "comprador"))):
        for nome in sorted(lojas[campo].dropna().unique(), key=str):
            if nome == SEM_COMPRADOR or not str(nome).strip():
                continue
            parte = lojas[lojas[campo] == nome]
            andamento = None
            if campo == "gerente":
                andamento = aprovacao.andamento(decisoes[decisoes["gerente"] == nome])
            _gravar(pasta / f"Acompanhamento - {rotulo} - {nome_seguro(nome)}.xlsx",
                    f"D-LIST  ·  Acompanhamento do estoque  ·  {rotulo}: {nome}",
                    f"Itens aprovados para a D-LIST  ·  {posicao}", parte, grupo, andamento)
    _gravar(pasta / "Acompanhamento - Diretoria.xlsx",
            "D-LIST  ·  Acompanhamento do estoque  ·  Diretoria",
            f"Rede Top e Preceiro  ·  {posicao}", lojas, ("Gerente", "gerente"),
            aprovacao.andamento(decisoes))
    return pasta
