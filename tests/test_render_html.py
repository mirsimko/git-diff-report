from pathlib import Path

from git_diff_report.llm_packet import AppliedOrder
from git_diff_report.model import CommitRecord, DiffRow, DiffSnippet, FileChange, RepoSpec, Report
from git_diff_report.render_html import render_report_html, write_report_html


def _report(tmp_path: Path) -> Report:
    repo = RepoSpec("Repo", tmp_path)
    snippet = DiffSnippet(
        id="snippet:abc:file_py:0",
        commit_sha="abc",
        file_id="file_py",
        file_path="file.py",
        hunk_header="@@ -1 +1 @@",
        old_start=1,
        old_count=1,
        new_start=1,
        new_count=1,
        old_rows=(),
        new_rows=(),
        old_excerpt="<script>old</script>",
        new_excerpt="print('new')",
        deterministic_score=80,
        deterministic_reason="source code",
    )
    file_change = FileChange(
        id="file_py",
        status="M",
        old_path="file.py",
        new_path="file.py",
        old_lines=("<script>old</script>",),
        new_lines=("print('new')",),
        binary=False,
        snippets=(snippet,),
        omitted_reason=None,
    )
    commit = CommitRecord(
        id="commit:abc",
        repo=repo,
        sha="abc",
        short_sha="abc",
        author_name="A",
        author_email="a@example.test",
        authored_date="2026-05-14T00:00:00+09:00",
        refs=("origin/main",),
        subject="Change file",
        stat="1 file changed",
        file_changes=(file_change,),
        deterministic_rank=1,
        deterministic_score=80,
        deterministic_reason="source code",
        context_only=False,
    )
    return Report(
        title="Report",
        generated_at="2026-05-14T00:00:00+09:00",
        since="2026-05-11",
        until=None,
        repos=(repo,),
        fetch_results=(),
        included_commits=(commit,),
        context_commits=(),
        excluded_summary=(),
        author_filters=(),
    )


def test_html_is_self_contained_and_escapes_source(tmp_path: Path) -> None:
    html = render_report_html(_report(tmp_path), commentary_template=True, applied_order=None)

    assert "https://" not in html
    assert "<col class=\"lncol\">" in html
    assert "<span" in html
    assert "&lt;" in html
    assert "&gt;" in html
    assert "<script>old</script>" not in html
    assert "<section id=\"overall-commentary\">" in html
    assert ".sdiff .tok-" in html
    assert "class=\"highlight\"" not in html
    assert "<span class=\"raw\">" not in html


def test_applied_commentary_is_inserted_by_id(tmp_path: Path) -> None:
    order = AppliedOrder(
        overall_summary_html="<p>Summary</p>",
        commit_commentary={"commit:abc": "<ul><li>Commit note</li></ul>"},
        snippet_commentary={"snippet:abc:file_py:0": "<p>Snippet note</p>"},
    )

    html = render_report_html(_report(tmp_path), commentary_template=False, applied_order=order)

    assert "<p>Summary</p>" in html
    assert "<ul><li>Commit note</li></ul>" in html
    assert "<p>Snippet note</p>" in html
    assert "LLM-applied order" in html


def test_diff_rows_do_not_render_extra_blank_lines(tmp_path: Path) -> None:
    report = _report(tmp_path)
    snippet = report.included_commits[0].file_changes[0].snippets[0]
    row_snippet = DiffSnippet(
        **{
            **snippet.__dict__,
            "old_rows": (DiffRow(1, None, "value = 1", "delete"),),
            "new_rows": (DiffRow(None, 1, "value = 2", "insert"),),
        }
    )
    file_change = report.included_commits[0].file_changes[0]
    commit = report.included_commits[0].with_file_changes(
        (FileChange(**{**file_change.__dict__, "snippets": (row_snippet,)}),)
    )
    report = Report(**{**report.__dict__, "included_commits": (commit,)})

    html = render_report_html(report, commentary_template=False, applied_order=None)

    assert "value = 1\n</td>" not in html
    assert "value = 2\n</td>" not in html
    assert "<td class=\"code delete\"><span" in html
    assert "<td class=\"code insert\"><span" in html


def test_inserted_lines_are_splayed_against_blank_old_rows(tmp_path: Path) -> None:
    report = _report(tmp_path)
    snippet = report.included_commits[0].file_changes[0].snippets[0]
    row_snippet = DiffSnippet(
        **{
            **snippet.__dict__,
            "old_rows": (
                DiffRow(10, None, "before()", "equal"),
                DiffRow(11, None, "after()", "equal"),
            ),
            "new_rows": (
                DiffRow(None, 10, "before()", "equal"),
                DiffRow(None, 11, "inserted_one()", "insert"),
                DiffRow(None, 12, "inserted_two()", "insert"),
                DiffRow(None, 13, "after()", "equal"),
            ),
        }
    )
    file_change = report.included_commits[0].file_changes[0]
    commit = report.included_commits[0].with_file_changes(
        (FileChange(**{**file_change.__dict__, "snippets": (row_snippet,)}),)
    )
    report = Report(**{**report.__dict__, "included_commits": (commit,)})

    html = render_report_html(report, commentary_template=False, applied_order=None)

    assert (
        "<tr><td class=\"ln\">10</td><td class=\"code equal\">"
        in html
    )
    assert html.count("<td class=\"code blank\"><span class=\"x\"></span></td><td class=\"ln\">11</td><td class=\"code insert\">") == 1
    assert html.count("<td class=\"code blank\"><span class=\"x\"></span></td><td class=\"ln\">12</td><td class=\"code insert\">") == 1
    assert "<td class=\"ln\">11</td><td class=\"code equal\">" in html
    assert "<td class=\"ln\">13</td><td class=\"code equal\">" in html


def test_writer_creates_click_through_commit_pages(tmp_path: Path) -> None:
    output = tmp_path / "report.html"

    write_report_html(_report(tmp_path), output, commentary_template=True, applied_order=None)

    index = output.read_text(encoding="utf-8")
    pages = sorted((tmp_path / "report_files").glob("*.html"))
    assert len(pages) == 1
    detail = pages[0].read_text(encoding="utf-8")

    assert "report_files/commit-001-repo-abc.html" in index
    assert "<table class=\"sdiff\">" not in index
    assert "<table class=\"sdiff\">" in detail
    assert "Back to report index" in detail
    assert "../report.html" in detail
