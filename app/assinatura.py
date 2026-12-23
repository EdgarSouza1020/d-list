"""Assinatura inicial (etiqueta do topo) e final dos e-mails, iguais em todos os projetos.

Se o padrão oficial mudar, ajuste só estas duas funções (ou substitua este arquivo pelo
`app/assinatura.py` do projeto que já tem o padrão, mantendo os mesmos nomes de função).
"""

MUTED = "#5f6f89"
AZUL_CLARO = "#6fa3ff"  # o sublinhado da etiqueta: um azul mais claro que a faixa do topo


def etiqueta_topo() -> str:
    """A etiqueta no alto do e-mail, antes do título: texto com sublinhado azul."""
    return (f'<div style="margin-bottom:10px"><span style="display:inline-block;'
            f'padding-bottom:3px;border-bottom:2px solid {AZUL_CLARO};font-size:11px;'
            f'font-weight:700;color:#fff;letter-spacing:.6px">'
            "MENSAGEM AUTOMÁTICA · IA GTOP</span></div>")


def bloco_assinatura(usa_ia: bool = False) -> str:
    """A primeira linha do fecho do e-mail. `usa_ia`: há texto escrito por IA (o d-list não usa)."""
    aviso = " Texto escrito com apoio de IA." if usa_ia else ""
    return (f'<div style="font-size:11px;font-weight:700;color:{MUTED};line-height:1.5">'
            f"Mensagem automática · IA GTOP{aviso}</div>")
