"""A planilha de aprovação: o comprador e o gerente marcam Aprovar ou Rejeitar em cada item.

Todo mês o sistema cria `D-LIST AAAA-MM - Aprovação.xlsx` na pasta compartilhada
(`D_LIST_APROVACAO_DIR`) com os itens sugeridos. **Nunca sobrescreve** uma planilha que já existe,
para não apagar as respostas. O item só é aprovado para a D-LIST quando os DOIS marcam Aprovar.
"""

from pathlib import Path

import pandas as pd
import xlsxwriter

from app import config
from app.formato import nome_seguro, rotulo_mercado
from app.sales import SEM_INFORMACAO, is_excluded_buyer

APROVAR, REJEITAR = "Aprovar", "Rejeitar"
APROVADO, REJEITADO, PENDENTE = "Aprovado", "Rejeitado", "Pendente"
PADRAO_ARQUIVO = "**/D-LIST ????-?? - Aprovação - *.xlsx"
LINHA_CABECALHO = 1  # a linha 0 é a orientação
MESES_SEM_REPETIR_REJEITADO = 6  # um item rejeitado só volta a ser sugerido depois disso

COLUNAS = ["Bandeira", "Código", "Produto", "Subgrupo", "Comprador", "Gerente", "Mercado",
           "Estoque (R$ a custo)", "Decisão do comprador", "Decisão do gerente", "Situação",
           "Comentário"]
LARGURAS = [11, 10, 44, 24, 22, 22, 36, 14, 16, 16, 12, 40]


def nome_do_arquivo(mes: pd.Timestamp, comprador: str) -> str:
    return f"D-LIST {mes:%Y-%m} - Aprovação - {nome_seguro(comprador)}.xlsx"


def situacao(decisao_comprador, decisao_gerente) -> str:
    """Aprovado só com os dois Aprovar; basta um Rejeitar para rejeitar; senão, pendente."""
    decisoes = {str(decisao_comprador).strip(), str(decisao_gerente).strip()}
    if decisoes == {APROVAR}:
        return APROVADO
    if REJEITAR in decisoes:
        return REJEITADO
    return PENDENTE


def tabela_para_decidir(classificacao: pd.DataFrame) -> pd.DataFrame:
    """Os itens sugeridos, do maior para o menor estoque parado, com o que se precisa para
    decidir."""
    d = classificacao[classificacao["sugerido_dlist"]].sort_values("valor_estoque",
                                                                   ascending=False)
    mercado = [rotulo_mercado(p, c) for p, c in zip(d["performance_mercado"], d["mercado_curva"])]
    return pd.DataFrame({
        "Bandeira": d["bandeira"], "Código": d["cod_produto"], "Produto": d["produto"],
        "Subgrupo": d["subgrupo"], "Comprador": d["comprador"], "Gerente": d["gerente"],
        "Mercado": mercado, "Estoque (R$ a custo)": d["valor_estoque"].round(0),
    }).reset_index(drop=True)


COL_COMPRADOR, COL_GERENTE, COL_SITUACAO = (COLUNAS.index(c) for c in (
    "Decisão do comprador", "Decisão do gerente", "Situação"))


def _formula_situacao(linha: int) -> str:
    """A fórmula da coluna Situação, na linha (0 = primeira) do Excel."""
    c, g = f"{chr(65 + COL_COMPRADOR)}{linha + 1}", f"{chr(65 + COL_GERENTE)}{linha + 1}"
    return (f'=IF(AND({c}="{APROVAR}",{g}="{APROVAR}"),"{APROVADO}",'
            f'IF(OR({c}="{REJEITAR}",{g}="{REJEITAR}"),"{REJEITADO}","{PENDENTE}"))')


def _desenhar(livro: xlsxwriter.Workbook, tabela: pd.DataFrame) -> None:
    ws = livro.add_worksheet("Itens")
    f = {
        "cab": livro.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#0082C8",
                                 "align": "center", "valign": "vcenter", "text_wrap": True,
                                 "border": 1}),
        "decisao": livro.add_format({"bg_color": "#FFF9E5", "border": 1, "align": "center"}),
        "centro": livro.add_format({"border": 1, "align": "center", "bold": True}),
        "txt": livro.add_format({"border": 1}),
        "brl": livro.add_format({"border": 1, "num_format": '"R$" #,##0'}),
    }
    ws.merge_range(0, 0, 0, len(COLUNAS) - 1,
                   "Preencha as colunas amarelas com Aprovar ou Rejeitar. O item só é aprovado "
                   "para a D-LIST quando o comprador E o gerente aprovam.",
                   livro.add_format({"italic": True, "font_color": "#627284"}))
    ws.set_row(LINHA_CABECALHO, 32)
    for col, (titulo, largura) in enumerate(zip(COLUNAS, LARGURAS)):
        ws.set_column(col, col, largura)
        ws.write(LINHA_CABECALHO, col, titulo, f["cab"])
    for i, registro in enumerate(tabela.itertuples(index=False), start=LINHA_CABECALHO + 1):
        for col, dado in enumerate(registro):
            ws.write(i, col, dado.item() if hasattr(dado, "item") else dado,
                     f["brl"] if COLUNAS[col].startswith("Estoque") else f["txt"])
        ws.write_blank(i, COL_COMPRADOR, None, f["decisao"])
        ws.write_blank(i, COL_GERENTE, None, f["decisao"])
        ws.write_formula(i, COL_SITUACAO, _formula_situacao(i), f["centro"], PENDENTE)
        ws.write_blank(i, len(COLUNAS) - 1, None, f["txt"])
    ultima = max(len(tabela) + LINHA_CABECALHO, LINHA_CABECALHO + 1)
    for col in (COL_COMPRADOR, COL_GERENTE):
        ws.data_validation(LINHA_CABECALHO + 1, col, ultima, col, {
            "validate": "list", "source": [APROVAR, REJEITAR], "ignore_blank": True})
    for texto, cor in ((APROVADO, "#C6EFCE"), (REJEITADO, "#FFC7CE"), (PENDENTE, "#EDEDED")):
        ws.conditional_format(LINHA_CABECALHO + 1, COL_SITUACAO, ultima, COL_SITUACAO, {
            "type": "cell", "criteria": "==", "value": f'"{texto}"',
            "format": livro.add_format({"bg_color": cor})})
    ws.autofilter(LINHA_CABECALHO, 0, ultima, len(COLUNAS) - 1)
    ws.freeze_panes(LINHA_CABECALHO + 1, 3)


def gravar_planilhas(classificacao: pd.DataFrame, mes: pd.Timestamp,
                     pasta: Path | None = None) -> dict:
    """Cria a planilha de aprovação do mês de cada comprador, em `<pasta>/AAAA-MM/`.

    **Nunca sobrescreve** uma planilha que já existe: as respostas ficam como estão. Os itens sem
    comprador no cadastro não têm a quem aprovar e ficam de fora (vêm contados no resultado).
    Devolve {"criadas": [...], "mantidas": [...], "sem_comprador": n}.
    """
    pasta = Path(pasta or config.APROVACAO_DIR) / f"{mes:%Y-%m}"
    sugeridos = classificacao[classificacao["sugerido_dlist"]]
    com_dono = sugeridos["comprador"].notna() & (sugeridos["comprador"] != SEM_INFORMACAO)
    resultado = {"criadas": [], "mantidas": [], "sem_comprador": int((~com_dono).sum())}
    for comprador, itens in sugeridos[com_dono].groupby("comprador"):
        arquivo = pasta / nome_do_arquivo(mes, comprador)
        if arquivo.exists():
            resultado["mantidas"].append(arquivo)
            continue
        pasta.mkdir(parents=True, exist_ok=True)
        temporario = arquivo.with_name(f"temp_{arquivo.name}")
        livro = xlsxwriter.Workbook(temporario)
        _desenhar(livro, tabela_para_decidir(itens))
        livro.close()
        temporario.replace(arquivo)
        resultado["criadas"].append(arquivo)
    return resultado


def ler_decisoes(pasta: Path | None = None) -> pd.DataFrame:
    """Todas as planilhas de aprovação da pasta (e das subpastas dos meses), uma linha por item,
    com a `situacao` calculada (Aprovado, Rejeitado ou Pendente) e o `mes_lista` de cada uma."""
    pasta = Path(pasta or config.APROVACAO_DIR)
    partes = []
    for arquivo in sorted(p for p in pasta.glob(PADRAO_ARQUIVO) if not p.name.startswith("~$")):
        try:
            tabela = pd.read_excel(arquivo, header=LINHA_CABECALHO, dtype=str)
        except PermissionError:
            print(f"Aviso: {arquivo.name} está bloqueada e não foi lida agora.")
            continue
        tabela = tabela.dropna(subset=["Código"]).fillna("")
        partes.append(pd.DataFrame({
            "bandeira": tabela["Bandeira"], "cod_produto": tabela["Código"],
            "produto": tabela["Produto"], "subgrupo": tabela["Subgrupo"],
            "comprador": tabela["Comprador"], "gerente": tabela["Gerente"],
            "decisao_comprador": tabela["Decisão do comprador"].str.strip(),
            "decisao_gerente": tabela["Decisão do gerente"].str.strip(),
            "mes_lista": arquivo.name[7:14],
        }))
    if not partes:
        return pd.DataFrame(columns=[
            "bandeira", "cod_produto", "produto", "subgrupo", "comprador", "gerente",
            "decisao_comprador", "decisao_gerente", "mes_lista", "situacao"])
    decisoes = pd.concat(partes, ignore_index=True)
    # planilhas de meses anteriores ainda podem ter quem saiu do escopo: não conta, não cobra
    decisoes = decisoes[~is_excluded_buyer(decisoes["comprador"])].reset_index(drop=True)
    decisoes["situacao"] = [situacao(c, g) for c, g in
                            zip(decisoes["decisao_comprador"], decisoes["decisao_gerente"])]
    return decisoes



def aprovados(decisoes: pd.DataFrame) -> pd.DataFrame:
    """Os itens aprovados pelos dois. Se o mesmo item aparece em dois meses, vale o mais antigo."""
    ok = decisoes[decisoes["situacao"] == APROVADO].sort_values("mes_lista")
    return ok.drop_duplicates(["bandeira", "cod_produto"]).reset_index(drop=True)


def andamento(decisoes: pd.DataFrame, por: str = "comprador") -> pd.DataFrame:
    """Quem já respondeu: por `por` (comprador ou gerente), quantos itens, quantas respostas de
    cada um e como estão (aprovados, rejeitados, pendentes)."""
    d = decisoes.assign(
        resp_comprador=decisoes["decisao_comprador"].isin([APROVAR, REJEITAR]),
        resp_gerente=decisoes["decisao_gerente"].isin([APROVAR, REJEITAR]),
        aprovado=decisoes["situacao"] == APROVADO, rejeitado=decisoes["situacao"] == REJEITADO,
        pendente=decisoes["situacao"] == PENDENTE,
    )
    return d.groupby(por).agg(
        itens=("cod_produto", "size"), resp_comprador=("resp_comprador", "sum"),
        resp_gerente=("resp_gerente", "sum"), aprovados=("aprovado", "sum"),
        rejeitados=("rejeitado", "sum"), pendentes=("pendente", "sum"),
    ).reset_index().sort_values("pendentes", ascending=False).reset_index(drop=True)



def vigentes(decisoes: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por item: a da planilha mais recente. Um item que continua sem resposta em meses
    seguidos aparece em várias planilhas, mas só a última conta (para não cobrar duas vezes)."""
    return decisoes.sort_values("mes_lista", kind="stable").drop_duplicates(
        ["bandeira", "cod_produto"], keep="last").reset_index(drop=True)


def aplicar_historico(classificacao: pd.DataFrame, decisoes: pd.DataFrame,
                      hoje: pd.Timestamp) -> pd.DataFrame:
    """O que já foi decidido em meses anteriores, para não perguntar de novo:

    - **aprovado** (comprador e gerente): continua na análise enquanto o item estiver ativo em
      alguma loja, mas vira `em_bloqueio` (com `aprovado_em`) e deixa de ser sugestão nova;
    - **rejeitado** há menos de 6 meses: deixa de ser sugerido (volta depois desse prazo).
    Devolve uma cópia com as colunas `em_bloqueio`, `aprovado_em` e `rejeitado_recente`.
    """
    r = classificacao.copy()
    r["em_bloqueio"], r["aprovado_em"], r["rejeitado_recente"] = False, "", False
    if decisoes.empty:
        return r
    chaves = list(zip(r["bandeira"], r["cod_produto"].astype(str)))

    aprovados_em = {(b, c): m for b, c, m in zip(*(aprovados(decisoes)[k] for k in (
        "bandeira", "cod_produto", "mes_lista")))}
    r["aprovado_em"] = [aprovados_em.get(k, "") for k in chaves]
    r["em_bloqueio"] = r["aprovado_em"] != ""

    rejeitados = decisoes[decisoes["situacao"] == REJEITADO]
    ultimo_mes = rejeitados.groupby(["bandeira", "cod_produto"])["mes_lista"].max()
    meses_desde = {
        k: (hoje.year - int(m[:4])) * 12 + hoje.month - int(m[5:7]) for k, m in ultimo_mes.items()
    }
    r["rejeitado_recente"] = [
        meses_desde.get(k, 99) < MESES_SEM_REPETIR_REJEITADO and not aprovado
        for k, aprovado in zip(chaves, r["em_bloqueio"])
    ]
    r["sugerido_dlist"] = r["sugerido_dlist"] & ~r["em_bloqueio"] & ~r["rejeitado_recente"]
    return r


COLUNAS_PENDENCIAS = ["tipo", "destinatario", "email", "assunto", "itens_pendentes", "total_itens",
                      "aprovados", "rejeitados"]


def pendencias(decisoes: pd.DataFrame, emails: dict[str, str]) -> pd.DataFrame:
    """Quem ainda precisa responder, para o n8n mandar o lembrete: uma linha por comprador (itens
    sem a decisão do comprador) e por gerente (itens sem a decisão do gerente). Item já rejeitado
    por um dos dois não está mais pendente. `emails` = {nome em minúsculas: e-mail}."""
    abertos = decisoes[decisoes["situacao"] == PENDENTE]
    abertos = abertos.merge(vigentes(decisoes)[["bandeira", "cod_produto", "mes_lista"]],
                            on=["bandeira", "cod_produto", "mes_lista"])  # só a planilha mais nova
    linhas = []
    for tipo, resposta in (("comprador", "decisao_comprador"), ("gerente", "decisao_gerente")):
        sem_resposta = abertos[~abertos[resposta].isin([APROVAR, REJEITAR])]
        for nome, itens in sem_resposta.groupby(tipo):
            if not str(nome).strip() or nome == SEM_INFORMACAO:
                continue
            todos = decisoes[decisoes[tipo] == nome]
            n = len(itens)
            linhas.append({
                "tipo": tipo, "destinatario": nome, "email": emails.get(str(nome).lower(), ""),
                "assunto": f"D-LIST: {n} {'item aguarda' if n == 1 else 'itens aguardam'} a sua "
                           "decisão",
                "itens_pendentes": n, "total_itens": len(todos),
                "aprovados": int((todos["situacao"] == APROVADO).sum()),
                "rejeitados": int((todos["situacao"] == REJEITADO).sum()),
            })
    return pd.DataFrame(linhas, columns=COLUNAS_PENDENCIAS)
