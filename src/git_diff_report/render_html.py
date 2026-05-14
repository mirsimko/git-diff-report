from __future__ import annotations

import html
from pathlib import Path
from typing import Protocol

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_for_filename
from pygments.util import ClassNotFound

from .llm_packet import AppliedOrder
from .model import CommitRecord, DiffSnippet, Report


class _SideRow(Protocol):
    old_lineno: int | None
    new_lineno: int | None
    text: str
    tag: str


def write_report_html(
    report: Report,
    output: Path,
    *,
    commentary_template: bool,
    applied_order: AppliedOrder | None,
) -> None:
    """Write a lightweight report index plus click-through commit pages."""
    pages_dir = output.with_name(f"{output.stem}_files")
    pages_dir.mkdir(parents=True, exist_ok=True)
    for stale_page in pages_dir.glob("commit-*.html"):
        stale_page.unlink()
    formatter = HtmlFormatter(nowrap=True, classprefix="tok-")
    page_paths: dict[str, str] = {}
    all_commits = (*report.included_commits, *report.context_commits)
    for index, commit in enumerate(all_commits, start=1):
        filename = _commit_page_filename(commit, index)
        page_paths[commit.id] = f"{pages_dir.name}/{filename}"
        (pages_dir / filename).write_text(
            _commit_page_html(
                commit,
                index,
                formatter,
                index_filename=output.name,
                commentary_template=commentary_template,
                applied_order=applied_order,
            ),
            encoding="utf-8",
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        _index_html(
            report,
            page_paths,
            commentary_template=commentary_template,
            applied_order=applied_order,
        ),
        encoding="utf-8",
    )


def render_report_html(report: Report, *, commentary_template: bool, applied_order: AppliedOrder | None) -> str:
    formatter = HtmlFormatter(nowrap=True, classprefix="tok-")
    css = formatter.get_style_defs(".sdiff")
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


def _index_html(
    report: Report,
    page_paths: dict[str, str],
    *,
    commentary_template: bool,
    applied_order: AppliedOrder | None,
) -> str:
    body = [
        *_document_head(report.title),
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
    body.extend(_commit_index(report.included_commits, page_paths, commentary_template, applied_order, "Matching Commits"))
    body.extend(_commit_index(report.context_commits, page_paths, commentary_template, applied_order, "Context Commits"))
    body.append("</body></html>")
    return "\n".join(body)


def _commit_page_html(
    commit: CommitRecord,
    index: int,
    formatter: HtmlFormatter,
    *,
    index_filename: str,
    commentary_template: bool,
    applied_order: AppliedOrder | None,
) -> str:
    title = f"{commit.repo.name} {commit.short_sha}: {commit.subject}"
    body = [
        *_document_head(title, formatter),
        "<p><a href=\"../" + html.escape(index_filename) + "\">Back to report index</a></p>",
        f"<section class=\"commit-section\" data-commit=\"{html.escape(commit.id)}\">",
        f"<h1>{html.escape(commit.repo.name)} {html.escape(commit.short_sha)}: {html.escape(commit.subject)}</h1>",
        f"<p>{html.escape(commit.author_name)} &lt;{html.escape(commit.author_email)}&gt; {html.escape(commit.authored_date)}</p>",
        f"<p><strong>Commit #{index}</strong> · {len([snippet for change in commit.file_changes for snippet in change.snippets])} snippets</p>",
        f"<pre>{html.escape(commit.stat)}</pre>",
    ]
    if applied_order and applied_order.commit_html(commit.id):
        body.append(f"<div class=\"commit-commentary\">{applied_order.commit_html(commit.id)}</div>")
    elif commentary_template:
        body.append("<div class=\"commit-commentary placeholder\">Commit commentary pending.</div>")
    for snippet_index, snippet in enumerate([snippet for change in commit.file_changes for snippet in change.snippets], start=1):
        body.append(_snippet_html(snippet, snippet_index, formatter, commentary_template, applied_order))
    body.append("</section></body></html>")
    return "\n".join(body)


def _commit_index(
    commits: tuple[CommitRecord, ...],
    page_paths: dict[str, str],
    commentary_template: bool,
    applied_order: AppliedOrder | None,
    heading: str,
) -> list[str]:
    if not commits:
        return [f"<section class=\"repo-empty\"><h2>{html.escape(heading)}</h2><p>No matching commits.</p></section>"]
    body = [f"<section><h2>{html.escape(heading)}</h2>", "<ol class=\"commit-list\">"]
    for commit in commits:
        snippets = [snippet for change in commit.file_changes for snippet in change.snippets]
        body.append(f"<li class=\"commit-card\" data-commit=\"{html.escape(commit.id)}\">")
        body.append(
            f"<h3><a href=\"{html.escape(page_paths[commit.id])}\">{html.escape(commit.repo.name)} "
            f"{html.escape(commit.short_sha)}: {html.escape(commit.subject)}</a></h3>"
        )
        body.append(f"<p>{html.escape(commit.author_name)} &lt;{html.escape(commit.author_email)}&gt; {html.escape(commit.authored_date)}</p>")
        body.append(f"<p>{len(commit.file_changes)} files · {len(snippets)} snippets · score {commit.deterministic_score}</p>")
        if applied_order and applied_order.commit_html(commit.id):
            body.append(f"<div class=\"commit-commentary\">{applied_order.commit_html(commit.id)}</div>")
        elif commentary_template:
            body.append("<div class=\"commit-commentary placeholder\">Commit commentary pending.</div>")
        body.append("</li>")
    body.extend(["</ol>", "</section>"])
    return body


def _document_head(title: str, formatter: HtmlFormatter | None = None) -> list[str]:
    css = formatter.get_style_defs(".sdiff") if formatter else ""
    return [
        "<!doctype html>",
        "<html><head><meta charset=\"utf-8\">",
        f"<title>{html.escape(title)}</title>",
        "<style>",
        css,
        _base_css(),
        "</style></head><body>",
    ]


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
    for old, new in _paired_rows(old_rows, new_rows):
        old_text = old.text if old else ""
        new_text = new.text if new else ""
        out.append(
            "<tr>"
            f"<td class=\"ln\">{'' if old is None or old.old_lineno is None else old.old_lineno}</td>"
            f"<td class=\"code {html.escape(old.tag if old else 'blank')}\">{_highlight(snippet.file_path, old_text, formatter)}</td>"
            f"<td class=\"ln\">{'' if new is None or new.new_lineno is None else new.new_lineno}</td>"
            f"<td class=\"code {html.escape(new.tag if new else 'blank')}\">{_highlight(snippet.file_path, new_text, formatter)}</td>"
            "</tr>"
        )
    out.append("</tbody></table></section>")
    return "\n".join(out)


def _paired_rows(old_rows: tuple[_SideRow, ...], new_rows: tuple[_SideRow, ...]) -> list[tuple[_SideRow | None, _SideRow | None]]:
    if not old_rows and not new_rows:
        return [(None, None)]
    rows: list[tuple[_SideRow | None, _SideRow | None]] = []
    old_index = 0
    new_index = 0
    while old_index < len(old_rows) or new_index < len(new_rows):
        old = old_rows[old_index] if old_index < len(old_rows) else None
        new = new_rows[new_index] if new_index < len(new_rows) else None
        if old is None:
            rows.append((None, new))
            new_index += 1
        elif new is None:
            rows.append((old, None))
            old_index += 1
        elif old.tag == "equal" and new.tag == "equal":
            rows.append((old, new))
            old_index += 1
            new_index += 1
        elif old.tag == "equal":
            rows.append((None, new))
            new_index += 1
        elif new.tag == "equal":
            rows.append((old, None))
            old_index += 1
        else:
            rows.append((old, new))
            old_index += 1
            new_index += 1
    return rows


def _highlight(filename: str, code: str, formatter: HtmlFormatter) -> str:
    try:
        lexer = get_lexer_for_filename(filename, stripnl=False)
    except ClassNotFound:
        lexer = TextLexer(stripnl=False)
    rendered = highlight(code, lexer, formatter).rstrip("\n")
    if "<span" not in rendered:
        return f"<span class=\"x\">{rendered}</span>"
    return rendered


def _dom_id(value: str) -> str:
    return value.replace(":", "-").replace("/", "-")


def _commit_page_filename(commit: CommitRecord, index: int) -> str:
    return f"commit-{index:03d}-{_slug(commit.repo.name)}-{_slug(commit.short_sha)}.html"


def _slug(value: str) -> str:
    slug = "".join(char.lower() if char.isalnum() else "-" for char in value)
    return "-".join(part for part in slug.split("-") if part) or "item"


def _base_css() -> str:
    return """
body { font-family: system-ui, sans-serif; margin: 24px; color: #222; }
.commit-list { list-style: none; padding: 0; }
.commit-card { border-top: 1px solid #bbb; padding: 14px 0; }
.commit-card h3 { margin-bottom: 4px; }
.commit-section { border-top: 1px solid #bbb; padding-top: 16px; margin-top: 24px; }
a { color: #164a7a; }
.placeholder { color: #666; font-style: italic; }
.sdiff { width: 100%; table-layout: fixed; border-collapse: collapse; border-spacing: 0; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; line-height: 1.35; }
.sdiff col.lncol { width: 42px; }
.sdiff col.codecol { width: calc((100% - 84px) / 2); }
.sdiff td { vertical-align: top; border-top: 1px solid #eee; height: 1.35em; }
.ln { color: #777; text-align: right; padding: 0 8px 0 0; user-select: none; white-space: nowrap; }
.code { white-space: pre-wrap; overflow-wrap: anywhere; padding: 0 8px; }
.delete { background: #ffecec; }
.insert { background: #eaffea; }
.blank { background: #f8f8f8; }
"""
