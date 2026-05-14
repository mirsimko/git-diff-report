import json
from pathlib import Path

import pytest

from git_diff_report.llm_packet import apply_order_to_report, write_llm_packet
from git_diff_report.model import CommitRecord, DiffSnippet, FileChange, RepoSpec, Report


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
        old_excerpt="old",
        new_excerpt="new",
        deterministic_score=80,
        deterministic_reason="source code",
    )
    file_change = FileChange(
        id="file_py",
        status="M",
        old_path="file.py",
        new_path="file.py",
        old_lines=("old",),
        new_lines=("new",),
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
        author_filters=("A",),
    )


def _report_with_context(tmp_path: Path) -> Report:
    report = _report(tmp_path)
    context_commit = report.included_commits[0]
    context_commit = type(context_commit)(
        **{
            **context_commit.__dict__,
            "id": "commit:context",
            "sha": "context",
            "short_sha": "context",
            "subject": "Context change",
            "context_only": True,
        }
    )
    return Report(
        title=report.title,
        generated_at=report.generated_at,
        since=report.since,
        until=report.until,
        repos=report.repos,
        fetch_results=report.fetch_results,
        included_commits=report.included_commits,
        context_commits=(context_commit,),
        excluded_summary=report.excluded_summary,
        author_filters=report.author_filters,
    )


def test_llm_packet_includes_commit_and_snippet_ids(tmp_path: Path) -> None:
    path = tmp_path / "report.llm.json"

    write_llm_packet(_report(tmp_path), path)

    packet = json.loads(path.read_text(encoding="utf-8"))
    assert packet["commits"][0]["id"] == "commit:abc"
    assert packet["commits"][0]["snippets"][0]["id"] == "snippet:abc:file_py:0"
    assert packet["commits"][0]["snippets"][0]["old_excerpt"] == "old"


def test_apply_order_rejects_unknown_commit_id(tmp_path: Path) -> None:
    order_path = tmp_path / "order.json"
    order_path.write_text(json.dumps({"commit_order": ["commit:missing"]}), encoding="utf-8")

    with pytest.raises(ValueError, match="unknown commit"):
        apply_order_to_report(_report(tmp_path), order_path)


def test_missing_snippet_ids_fall_back_to_deterministic_order(tmp_path: Path) -> None:
    order_path = tmp_path / "order.json"
    order_path.write_text(json.dumps({"commit_order": ["commit:abc"], "snippet_order": {"commit:abc": []}}), encoding="utf-8")

    ordered = apply_order_to_report(_report(tmp_path), order_path)

    assert ordered.included_commits[0].file_changes[0].snippets[0].id == "snippet:abc:file_py:0"


def test_apply_order_accepts_context_commit_ids_from_packet(tmp_path: Path) -> None:
    order_path = tmp_path / "order.json"
    order_path.write_text(
        json.dumps({"commit_order": ["commit:context", "commit:abc"]}),
        encoding="utf-8",
    )

    ordered = apply_order_to_report(_report_with_context(tmp_path), order_path)

    assert ordered.context_commits[0].id == "commit:context"
    assert ordered.included_commits[0].id == "commit:abc"
