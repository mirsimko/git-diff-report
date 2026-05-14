from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class RepoSpec:
    name: str
    path: Path


@dataclass(frozen=True)
class FetchResult:
    repo: RepoSpec
    ok: bool
    stdout: str
    stderr: str
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class DiffRow:
    old_lineno: int | None
    new_lineno: int | None
    text: str
    tag: str


@dataclass(frozen=True)
class DiffSnippet:
    id: str
    commit_sha: str
    file_id: str
    file_path: str
    hunk_header: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    old_rows: tuple[DiffRow, ...]
    new_rows: tuple[DiffRow, ...]
    old_excerpt: str
    new_excerpt: str
    deterministic_score: int
    deterministic_reason: str


@dataclass(frozen=True)
class FileChange:
    id: str
    status: str
    old_path: str | None
    new_path: str | None
    old_lines: tuple[str, ...] | None
    new_lines: tuple[str, ...] | None
    binary: bool
    snippets: tuple[DiffSnippet, ...]
    omitted_reason: str | None = None


@dataclass(frozen=True)
class CommitRecord:
    id: str
    repo: RepoSpec
    sha: str
    short_sha: str
    author_name: str
    author_email: str
    authored_date: str
    refs: tuple[str, ...]
    subject: str
    stat: str
    file_changes: tuple[FileChange, ...]
    deterministic_rank: int
    deterministic_score: int
    deterministic_reason: str
    context_only: bool = False

    def with_file_changes(self, file_changes: tuple[FileChange, ...]) -> CommitRecord:
        return replace(self, file_changes=file_changes)


@dataclass(frozen=True)
class Report:
    title: str
    generated_at: str
    since: str
    until: str | None
    repos: tuple[RepoSpec, ...]
    fetch_results: tuple[FetchResult, ...]
    included_commits: tuple[CommitRecord, ...]
    context_commits: tuple[CommitRecord, ...]
    excluded_summary: tuple[str, ...]
    author_filters: tuple[str, ...] = ()


@dataclass(frozen=True)
class RepoCollection:
    included_commits: tuple[CommitRecord, ...]
    context_commits: tuple[CommitRecord, ...]
    excluded_summary: tuple[str, ...]
