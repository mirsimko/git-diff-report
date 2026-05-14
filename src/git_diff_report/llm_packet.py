from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .model import CommitRecord, FileChange, Report


@dataclass(frozen=True)
class AppliedOrder:
    overall_summary_html: str = ""
    commit_commentary: dict[str, str] | None = None
    snippet_commentary: dict[str, str] | None = None

    def commit_html(self, commit_id: str) -> str:
        return (self.commit_commentary or {}).get(commit_id, "")

    def snippet_html(self, snippet_id: str) -> str:
        return (self.snippet_commentary or {}).get(snippet_id, "")


def write_llm_packet(report: Report, path: Path) -> None:
    packet = {
        "report_title": report.title,
        "time_window": {"since": report.since, "until": report.until},
        "facts": {
            "repos_checked": [repo.name for repo in report.repos],
            "fetch_warnings": [warning for result in report.fetch_results for warning in result.warnings],
            "author_filters": list(report.author_filters),
        },
        "commits": [_commit_packet(commit) for commit in (*report.included_commits, *report.context_commits)],
    }
    path.write_text(json.dumps(packet, indent=2), encoding="utf-8")


def _commit_packet(commit: CommitRecord) -> dict[str, object]:
    snippets = [snippet for change in commit.file_changes for snippet in change.snippets]
    return {
        "id": commit.id,
        "repo": commit.repo.name,
        "sha": commit.sha,
        "author": f"{commit.author_name} <{commit.author_email}>",
        "date": commit.authored_date,
        "subject": commit.subject,
        "stat": commit.stat,
        "deterministic_rank": commit.deterministic_rank,
        "snippets": [
            {
                "id": snippet.id,
                "file": snippet.file_path,
                "hunk_header": snippet.hunk_header,
                "deterministic_score": snippet.deterministic_score,
                "deterministic_reason": snippet.deterministic_reason,
                "old_excerpt": snippet.old_excerpt,
                "new_excerpt": snippet.new_excerpt,
            }
            for snippet in snippets
        ],
    }


def load_order(path: Path) -> AppliedOrder:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return AppliedOrder(
        overall_summary_html=str(raw.get("overall_summary_html", "")),
        commit_commentary=dict(raw.get("commit_commentary", {})),
        snippet_commentary=dict(raw.get("snippet_commentary", {})),
    )


def apply_order_to_report(report: Report, path: Path) -> Report:
    raw = json.loads(path.read_text(encoding="utf-8"))
    known_included = {commit.id: commit for commit in report.included_commits}
    known_context = {commit.id: commit for commit in report.context_commits}
    known_commits = {**known_included, **known_context}
    ordered_ids = raw.get("commit_order", [])
    for commit_id in ordered_ids:
        if commit_id not in known_commits:
            raise ValueError(f"unknown commit id in order file: {commit_id}")
    ordered = [known_included[commit_id] for commit_id in ordered_ids if commit_id in known_included]
    ordered.extend(commit for commit in report.included_commits if commit.id not in ordered_ids)
    ordered_context = [known_context[commit_id] for commit_id in ordered_ids if commit_id in known_context]
    ordered_context.extend(commit for commit in report.context_commits if commit.id not in ordered_ids)
    snippet_orders = raw.get("snippet_order", {})
    ordered_commits = tuple(_apply_snippet_order(commit, snippet_orders.get(commit.id, [])) for commit in ordered)
    context_commits = tuple(_apply_snippet_order(commit, snippet_orders.get(commit.id, [])) for commit in ordered_context)
    return Report(
        title=report.title,
        generated_at=report.generated_at,
        since=report.since,
        until=report.until,
        repos=report.repos,
        fetch_results=report.fetch_results,
        included_commits=ordered_commits,
        context_commits=context_commits,
        excluded_summary=report.excluded_summary,
        author_filters=report.author_filters,
    )


def _apply_snippet_order(commit: CommitRecord, snippet_ids: list[str]) -> CommitRecord:
    known = {snippet.id: snippet for change in commit.file_changes for snippet in change.snippets}
    for snippet_id in snippet_ids:
        if snippet_id not in known:
            raise ValueError(f"unknown snippet id in order file: {snippet_id}")
    if not snippet_ids:
        return commit
    remaining = [snippet for change in commit.file_changes for snippet in change.snippets if snippet.id not in snippet_ids]
    ordered = tuple([known[snippet_id] for snippet_id in snippet_ids] + remaining)
    first = commit.file_changes[0]
    merged = FileChange(
        id=first.id,
        status=first.status,
        old_path=first.old_path,
        new_path=first.new_path,
        old_lines=first.old_lines,
        new_lines=first.new_lines,
        binary=first.binary,
        snippets=ordered,
        omitted_reason=first.omitted_reason,
    )
    return commit.with_file_changes((merged, *commit.file_changes[1:]))
