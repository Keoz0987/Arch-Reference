"""Renderização de resultados em HTML para o QTextBrowser.

Todo texto vindo de fontes externas é escapado. Links abrem no navegador.
"""

from __future__ import annotations

import html
from datetime import datetime

from ..arch.commands import install_commands
from ..models import Doc, Origin, Package, ToolResult


def esc(value: object) -> str:
    return html.escape(str(value or ""))


def fmt_date(iso: str | None) -> str:
    if not iso:
        return "data não informada"
    try:
        moment = datetime.fromisoformat(iso)
    except ValueError:
        return esc(iso)
    return moment.strftime("%d/%m/%Y %H:%M")


def _badge(text: str, kind: str = "neutral") -> str:
    colors = {
        "official": ("#1b5e20", "#e8f5e9"),
        "aur": ("#8a4b00", "#fff3e0"),
        "curated": ("#0d47a1", "#e3f2fd"),
        "wiki": ("#4a148c", "#f3e5f5"),
        "warn": ("#b71c1c", "#ffebee"),
        "neutral": ("#37474f", "#eceff1"),
    }
    fg, bg = colors.get(kind, colors["neutral"])
    return (
        f'<span style="color:{fg}; background:{bg}; padding:2px 7px; '
        f'border-radius:4px; font-size:9pt;">{esc(text)}</span>'
    )


def _source_line(label: str, fetched_at: str | None, stale: bool = False) -> str:
    text = f"Fonte: {esc(label)} · consultado em {fmt_date(fetched_at)}"
    if stale:
        text += " · <b>dados em cache (offline)</b>"
    return f'<p style="color:#546e7a; font-size:9pt; margin:2px 0;">{text}</p>'


def _package_rows(packages: list[Package]) -> str:
    rows = []
    for package in packages:
        if package.origin is Origin.OFFICIAL:
            origin = _badge(f"oficial · {package.repo}", "official")
        else:
            origin = _badge("AUR", "aur")
        version = esc(package.version) if package.version else "—"
        role = {
            "essential": "essencial",
            "recommended": "recomendado",
            "optional": "opcional",
        }.get(package.role, "")
        extra = f' <span style="color:#78909c;">({role})</span>' if role else ""
        if package.out_of_date:
            extra += " " + _badge("marcado como desatualizado", "warn")
        if package.source is None:
            extra += ' <span style="color:#78909c;">listado no catálogo; não retornado nesta busca</span>'
        note = f'<br><span style="color:#546e7a; font-size:9pt;">{esc(package.note)}</span>' if package.note else ""
        deps = ""
        if package.depends:
            shown = ", ".join(esc(d) for d in package.depends[:10])
            more = f" (+{len(package.depends) - 10})" if len(package.depends) > 10 else ""
            deps = (
                f'<br><span style="color:#546e7a; font-size:9pt;">'
                f"Dependências: {shown}{more}</span>"
            )
        rows.append(
            f"<tr><td style='padding:3px 10px 3px 0; white-space:nowrap;'>"
            f"<b>{esc(package.name)}</b></td>"
            f"<td style='padding:3px 10px 3px 0;'>{origin}</td>"
            f"<td style='padding:3px 10px 3px 0;'>{version}{extra}{note}{deps}</td></tr>"
        )
    return "<table style='border-collapse:collapse;'>" + "".join(rows) + "</table>"


def _commands_html(tool: ToolResult) -> str:
    commands = install_commands(tool.packages)
    if not commands:
        return ""
    blocks = []
    for command in commands:
        note = (
            f'<div style="color:#8a4b00; font-size:9pt; margin:2px 0 6px;">{esc(command.note)}</div>'
            if command.note
            else ""
        )
        blocks.append(
            f'<div style="margin:4px 0 10px;">'
            f'<div style="font-size:9pt; color:#37474f;">{esc(command.label)} '
            f'{_badge("Arch Linux", "official")}</div>'
            f'<pre style="background:#f5f5f5; color:#263238; border:1px solid #e0e0e0; '
            f'padding:8px; white-space:pre-wrap;">{esc(command.command)}</pre>{note}</div>'
        )
    return (
        '<h3 style="margin:16px 0 6px;">Comandos (apenas para consulta)</h3>'
        + "".join(blocks)
        + '<p style="color:#b71c1c; font-size:9pt;">Não execute comandos do Arch Linux '
        "neste sistema hospedeiro. O aplicativo não instala nada.</p>"
    )


def _docs_html(docs: list[Doc]) -> str:
    if not docs:
        return ""
    blocks = []
    for doc in docs:
        section = f" — seção: {esc(doc.section)}" if doc.section else ""
        excerpt = (
            f'<blockquote style="margin:6px 0; padding:6px 10px; border-left:3px solid #b0bec5; '
            f'color:#37474f;">{esc(doc.excerpt)}</blockquote>'
            if doc.excerpt
            else '<p style="color:#78909c; font-size:9pt;">Trecho não disponível; '
            "abra a documentação original.</p>"
        )
        revision = f" · revisão de {fmt_date(doc.revision)}" if doc.revision else ""
        blocks.append(
            f'<div style="margin:8px 0 14px;">'
            f'<a href="{esc(doc.url)}" style="font-weight:bold;">{esc(doc.title)}</a>'
            f'<span style="color:#546e7a; font-size:9pt;">{section}{revision}</span>'
            f"{excerpt}</div>"
        )
    return '<h3 style="margin:16px 0 6px;">Documentação</h3>' + "".join(blocks)


def tool_html(tool: ToolResult) -> str:
    badges = [_badge(tool.category or "Ferramenta")]
    if tool.curated:
        badges.append(_badge("catálogo curado", "curated"))
    if any(p.origin is Origin.OFFICIAL for p in tool.packages):
        badges.append(_badge("repositório oficial", "official"))
    if tool.has_aur:
        badges.append(_badge("AUR", "aur"))

    summary_label = (
        "Resumo do catálogo (pt-BR)" if tool.curated else "Descrição do repositório (en)"
    )
    primary = tool.primary_package
    source_html = ""
    if primary and primary.source:
        source_html = _source_line(
            primary.source.label, primary.source.fetched_at, primary.source.stale
        )

    notes = ""
    if tool.notes:
        notes = '<h3 style="margin:16px 0 6px;">Observações</h3><ul style="margin:4px 0 0 18px;">' + "".join(
            f"<li>{esc(note)}</li>" for note in tool.notes
        ) + "</ul>"
    hardware = ""
    if tool.hardware:
        hardware = (
            '<h3 style="margin:16px 0 6px;">Requisitos de hardware</h3>'
            '<ul style="margin:4px 0 0 18px;">'
            + "".join(f"<li>{esc(item)}</li>" for item in tool.hardware)
            + "</ul>"
        )
    matched = ""
    if tool.matched:
        matched = (
            '<p style="color:#546e7a; font-size:9pt; margin-top:14px;">'
            "Termos que casaram: " + esc(", ".join(tool.matched)) + "</p>"
        )

    return f"""
    <h2 style="margin:0 0 6px;">{esc(tool.name)}</h2>
    <div style="margin-bottom:10px;">{' '.join(badges)}</div>
    <p style="margin:8px 0; font-size:11pt;">{esc(tool.summary)}</p>
    <p style="color:#546e7a; font-size:9pt; margin:2px 0;">{summary_label}</p>
    {source_html}
    <h3 style="margin:16px 0 6px;">Pacotes</h3>
    {_package_rows(tool.packages)}
    {_commands_html(tool)}
    {_docs_html(tool.docs)}
    {notes}
    {hardware}
    {matched}
    <p style="color:#78909c; font-size:8.5pt; margin-top:18px;">
      Programa e pacote podem ter nomes diferentes. Versões e dependências vêm das
      fontes exibidas; quando não foram confirmadas, isso é indicado.
    </p>
    """


def doc_html(doc: Doc) -> str:
    badges = [_badge("ArchWiki", "wiki")]
    if doc.language == "pt":
        badges.append(_badge("página em português"))
    elif doc.language not in ("en", ""):
        badges.append(_badge("página traduzida"))
    section = f"<p style='margin:2px 0;'><b>Seção:</b> {esc(doc.section)}</p>" if doc.section else ""
    revision = (
        f"<p style='color:#546e7a; font-size:9pt;'>Revisão da página: {fmt_date(doc.revision)}</p>"
        if doc.revision
        else ""
    )
    source = _source_line(
        doc.source.label if doc.source else "ArchWiki",
        doc.source.fetched_at if doc.source else None,
        doc.source.stale if doc.source else False,
    )
    excerpt = (
        f'<blockquote style="margin:10px 0; padding:8px 12px; border-left:4px solid #b0bec5; '
        f'color:#263238; font-size:10.5pt;">{esc(doc.excerpt)}</blockquote>'
        if doc.excerpt
        else "<p>Trecho não disponível. Abra a documentação original.</p>"
    )
    return f"""
    <h2 style="margin:0 0 6px;">{esc(doc.title)}</h2>
    <div style="margin-bottom:8px;">{' '.join(badges)}</div>
    {section}
    {excerpt}
    {revision}
    {source}
    <p style="margin-top:14px;">
      <a href="{esc(doc.url)}">Abrir página completa na ArchWiki</a>
    </p>
    <p style="color:#78909c; font-size:8.5pt;">
      Trecho reproduzido da ArchWiki, com link para o documento original e data da revisão.
      Consulte a página para o conteúdo completo e atualizado.
    </p>
    """


def empty_html(examples: list[str]) -> str:
    links = "".join(
        f'<li><a href="search:{esc(example)}">{esc(example)}</a></li>' for example in examples
    )
    return f"""
    <h2 style="margin:0 0 8px;">Pesquise soluções para Arch Linux</h2>
    <p>Digite uma necessidade em português ou o nome de uma ferramenta.
    A busca consulta os repositórios oficiais, a AUR e a ArchWiki.</p>
    <p><b>Exemplos</b></p>
    <ul>{links}</ul>
    <p style="color:#546e7a; font-size:9pt;">
      Este aplicativo apenas pesquisa e exibe informações. Ele não instala pacotes,
      não executa comandos e não modifica o sistema. Os comandos exibidos são para
      Arch Linux, não para o sistema onde o app está rodando.
    </p>
    """


def warnings_html(warnings: list[str], offline: bool, elapsed_ms: int) -> str:
    if not warnings and not offline:
        return ""
    parts = []
    if offline:
        parts.append("Sem conexão: exibindo dados do cache local.")
    parts.extend(warnings)
    return (
        '<div style="background:#fff8e1; border:1px solid #ffe082; padding:6px 10px; '
        'margin-bottom:8px; font-size:9pt;">' + "<br>".join(esc(p) for p in parts) + "</div>"
    )
