"""O visual padrão dos e-mails: cores, moldura e blocos (HTML com estilos inline, que funciona
no Outlook e no Gmail). Segue o padrão dos e-mails dos outros projetos do grupo."""

from html import escape

from app.assinatura import bloco_assinatura, etiqueta_topo

NAVY, MUTED, LINE, SOFT = "#08254f", "#5f6f89", "#dde4f0", "#f3f6fb"
POS, NEG, AMBAR, AZUL = "#1a7a4c", "#b83a47", "#c77d0a", "#2a6df4"
TEXTO = "#33415c"


def titulo_secao(texto: str) -> str:
    return (f'<div style="margin-top:22px;font-size:13px;font-weight:700;color:{NAVY}">'
            f"{texto}</div>")


def paragrafo(texto: str, cor: str = TEXTO, tamanho: str = "14px") -> str:
    """Texto corrido. O `texto` pode ter HTML (negrito etc.): escape antes, se vier de fora."""
    return (f'<div style="font-size:{tamanho};color:{cor};line-height:1.55;margin-top:14px">'
            f"{texto}</div>")


def cartoes(itens: list[tuple[str, str, str]]) -> str:
    """Uma linha de cartões: cada item é (valor, rótulo, cor)."""
    celulas = "".join(
        f'<td style="background:#fff;border:1px solid {LINE};border-left:4px solid {cor};'
        f'border-radius:8px;padding:12px 14px;text-align:center">'
        f'<div style="font-size:22px;font-weight:700;color:{cor}">{valor}</div>'
        f'<div style="font-size:12px;color:{MUTED};margin-top:2px">{rotulo}</div></td>'
        for valor, rotulo, cor in itens
    )
    return (f'<table role="presentation" width="100%" cellspacing="8" cellpadding="0" '
            f'style="margin-top:12px"><tr>{celulas}</tr></table>')


def destaque(texto: str, cor: str = AMBAR) -> str:
    """Uma caixa de aviso com a barra lateral colorida."""
    return (f'<div style="margin-top:16px;border:1px solid {LINE};border-left:4px solid {cor};'
            f'border-radius:8px;background:#fff;padding:10px 14px;font-size:12.5px;'
            f'color:{TEXTO};line-height:1.5">{texto}</div>')


def tabela(cabecalho: list[str], linhas: list[list[str]], esquerda: int = 1) -> str:
    """Tabela simples. As `esquerda` primeiras colunas ficam à esquerda; as outras, à direita."""
    ths = "".join(
        f'<th style="padding:8px;font-size:11px;color:#fff;background:{NAVY};text-align:'
        f'{"left" if i < esquerda else "right"}">{escape(h)}</th>'
        for i, h in enumerate(cabecalho)
    )
    trs = "".join(
        "<tr>" + "".join(
            f'<td style="padding:7px 8px;border-bottom:1px solid #e8edf6;font-size:12px;'
            f'text-align:{"left" if i < esquerda else "right"}">{celula}</td>'
            for i, celula in enumerate(linha)
        ) + "</tr>"
        for linha in linhas
    )
    return (f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            f'style="margin-top:8px;border-collapse:collapse;background:#fff;'
            f'border:1px solid {LINE}"><tr>{ths}</tr>{trs}</table>')


def moldura(titulo: str, subtitulo: str, corpo: str, rodape: str = "") -> str:
    """A página do e-mail: faixa azul com o título, o `corpo`, o `rodape` e a assinatura."""
    sub = (f'<div style="font-size:12.5px;color:#c3cfeb;margin-top:6px">{subtitulo}</div>'
           if subtitulo else "")
    nota = (f'<div style="font-size:11px;color:{MUTED};line-height:1.5;margin-top:2px">'
            f"{rodape}</div>" if rodape else "")
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>{escape(titulo)}</title></head>
<body style="margin:0;background:{SOFT};font-family:'Segoe UI',Arial,sans-serif">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">
<tr><td align="center" style="padding:20px 12px">
<table role="presentation" width="640" cellspacing="0" cellpadding="0"
 style="max-width:640px;width:100%">
<tr><td style="background:{NAVY};border-radius:12px 12px 0 0;padding:20px 24px">
{etiqueta_topo()}
<div style="font-size:11px;font-weight:700;color:#c3cfeb;letter-spacing:.4px">
GRUPO GTOP / D-LIST</div>
<div style="font-size:22px;font-weight:700;color:#fff;margin-top:4px">
{escape(titulo)}</div>{sub}</td></tr>
<tr><td style="padding:6px 24px 24px;background:{SOFT}">
{corpo}
<div style="margin-top:22px;padding-top:12px;border-top:1px solid {LINE}">
{bloco_assinatura()}
{nota}</div>
</td></tr></table></td></tr></table></body></html>"""
