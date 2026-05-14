from __future__ import annotations

import html

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_for_filename
from pygments.util import ClassNotFound

from .llm_packet import AppliedOrder
from .model import DiffSnippet, Report


def render_report_html(report: Report, *, commentary_template: bool, applied_order: AppliedOrder | None) -> str:
    formatter = HtmlFormatter(nowrap=True)
    css = formatter.get_style_defs(".highlight")
    body = [
        "<!doctype html>",
        "<html><head><meta charset=\"utf-8\">",
        f"<title>{html.escape(report.title)}</title>",
        "<style>",
        css,
        _base_css(),
        "</style></head><body>",
        f"<h1>{html.escape(report.title)}</h1>",
        f"<p>Generated {html.escape(report.generated_at)}. Window: {html.escape(report.since)} to {html.escape(report.until or 'now')}.</p>",
        "<p><strong>Order:</strong> " + ("LLM-applied order" if applied_order else "deterministic initial order") + "</p>",
        "<section id=\"overall-commentary\">",
    ]
    if applied_order and applied_order.overall_summary_html:
        body.append(applied_order.overall_summary_html)
    elif commentary_template:
        body.append("<p class=\"placeholder\">Overall commentary pending.</p>")
    body.append("</section>")
    body.extend(_warnings(report))
    body.extend(_commit_sections(report.included_commits, formatter, commentary_template, applied_order, "Matching Commits"))
    body.extend(_commit_sections(report.context_commits, formatter, commentary_template, applied_order, "Context Commits"))
    body.append("</body></html>")
    return "\n".join(body)


def _warnings(report: Report) -> list[str]:
    items = [warning for result in report.fetch_results for warning in result.warnings]
    items.extend(report.excluded_summary)
    if not items:
        return []
    return ["<section id=\"warnings\"><h2>Warnings</h2><ul>", *[f"<li>{html.escape(item)}</li>" for item in items], "</ul></section>"]


def _commit_sections(commits, formatter: HtmlFormatter, commentary_template: bool, applied_order: AppliedOrder | None, heading: str) -> list[str]:
    if not commits:
        return [f"<section class=\"repo-empty\"><h2>{html.escape(heading)}</h2><p>No matching commits.</p></section>"]
    body = [f"<h2>{html.escape(heading)}</h2>"]
    for commit in commits:
        body.append(f"<section class=\"commit-section\" data-commit=\"{html.escape(commit.id)}\">")
        body.append(f"<h3>{html.escape(commit.repo.name)} {html.escape(commit.short_sha)}: {html.escape(commit.subject)}</h3>")
        body.append(f"<p>{html.escape(commit.author_name)} &lt;{html.escape(commit.author_email)}&gt; {html.escape(commit.authored_date)}</p>")
        body.append(f"<pre>{html.escape(commit.stat)}</pre>")
        if applied_order and applied_order.commit_html(commit.id):
            body.append(f"<div class=\"commit-commentary\">{applied_order.commit_html(commit.id)}</div>")
        elif commentary_template:
            body.append("<div class=\"commit-commentary placeholder\">Commit commentary pending.</div>")
        for index, snippet in enumerate([snippet for change in commit.file_changes for snippet in change.snippets], start=1):
            body.append(_snippet_html(snippet, index, formatter, commentary_template, applied_order))
        body.append("</section>")
    return body


def _snippet_html(
    snippet: DiffSnippet,
    importance: int,
    formatter: HtmlFormatter,
    commentary_template: bool,
    applied_order: AppliedOrder | None,
) -> str:
    old_rows = snippet.old_rows or (type("Row", (), {"old_lineno": snippet.old_start, "text": snippet.old_excerpt, "tag": "equal"})(),)
    new_rows = snippet.new_rows or (type("Row", (), {"new_lineno": snippet.new_start, "text": snippet.new_excerpt, "tag": "equal"})(),)
    out = [
        f"<section class=\"snippet\" id=\"{html.escape(_dom_id(snippet.id))}\" data-snippet=\"{html.escape(snippet.id)}\">",
        f"<h5>Importance #{importance}: {html.escape(snippet.file_path)} {html.escape(snippet.hunk_header)}</h5>",
    ]
    if applied_order and applied_order.snippet_html(snippet.id):
        out.append(f"<div class=\"snippet-commentary\">{applied_order.snippet_html(snippet.id)}</div>")
    elif commentary_template:
        out.append("<div class=\"snippet-commentary placeholder\">Snippet commentary pending.</div>")
    out.append("<table class=\"sdiff\"><colgroup><col class=\"lncol\"><col class=\"codecol\"><col class=\"lncol\"><col class=\"codecol\"></colgroup>")
    out.append("<tbody>")
    row_count = max(len(old_rows), len(new_rows), 1)
    for idx in range(row_count):
        old = old_rows[idx] if idx < len(old_rows) else None
        new = new_rows[idx] if idx < len(new_rows) else None
        old_text = old.text if old else ""
        new_text = new.text if new else ""
        out.append(
            "<tr>"
            f"<td class=\"ln\">{'' if old is None or old.old_lineno is None else old.old_lineno}</td>"
            f"<td class=\"code {html.escape(old.tag if old else 'blank')}\"><span class=\"raw\">{html.escape(old_text)}</span>{_highlight(snippet.file_path, old_text, formatter)}</td>"
            f"<td class=\"ln\">{'' if new is None or new.new_lineno is None else new.new_lineno}</td>"
            f"<td class=\"code {html.escape(new.tag if new else 'blank')}\"><span class=\"raw\">{html.escape(new_text)}</span>{_highlight(snippet.file_path, new_text, formatter)}</td>"
            "</tr>"
        )
    out.append("</tbody></table></section>")
    return "\n".join(out)


def _highlight(filename: str, code: str, formatter: HtmlFormatter) -> str:
    try:
        lexer = get_lexer_for_filename(filename, stripnl=False)
    except ClassNotFound:
        lexer = TextLexer(stripnl=False)
    rendered = highlight(code, lexer, formatter)
    if "<span" not in rendered:
        return f"<span class=\"x\">{rendered}</span>"
    return rendered


def _dom_id(value: str) -> str:
    return value.replace(":", "-").replace("/", "-")


def _base_css() -> str:
    return """
body { font-family: system-ui, sans-serif; margin: 24px; color: #222; }
.commit-section { border-top: 1px solid #bbb; padding-top: 16px; margin-top: 24px; }
.placeholder { color: #666; font-style: italic; }
.sdiff { width: 100%; table-layout: fixed; border-collapse: collapse; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
.sdiff col.lncol { width: 42px; }
.sdiff col.codecol { width: calc((100% - 84px) / 2); }
.sdiff td { vertical-align: top; border-top: 1px solid #eee; }
.ln { color: #777; text-align: right; padding-right: 8px; user-select: none; }
.code { white-space: pre-wrap; overflow-wrap: anywhere; padding: 0 8px; }
.raw { display: none; }
.delete { background: #ffecec; }
.insert { background: #eaffea; }
.blank { background: #f8f8f8; }
"""
