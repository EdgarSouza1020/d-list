"""Assinatura inicial (etiqueta do topo) e final dos e-mails, iguais em todos os projetos.

ATENÇÃO: estas duas funções são um modelo neutro. Para usar a assinatura oficial, substitua este
arquivo pelo `app/assinatura.py` do projeto que já tem o padrão (mantendo os mesmos nomes de
função e parâmetros): o resto do d-list não precisa mudar.
"""

MUTED = "#5f6f89"
LINE = "#dde4f0"


def etiqueta_topo() -> str:
    """O que aparece no alto do e-mail, antes do título. Vazio por enquanto."""
    return ""


def bloco_assinatura(usa_ia: bool = False) -> str:
    """O fecho do e-mail. `usa_ia` indica se há texto escrito por IA (o d-list não usa)."""
    aviso = " Texto escrito com apoio de IA." if usa_ia else ""
    return (
        f'<div style="margin-top:14px;font-size:11px;color:{MUTED};line-height:1.5">'
        f"Mensagem automática do Comercial · Grupo GTOP. Não responda este e-mail.{aviso}</div>"
    )
