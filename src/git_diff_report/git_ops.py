from __future__ import annotations

import re
import subprocess
from dataclasses import replace
from pathlib import Path

from .model import CommitRecord, FileChange, RepoCollection, RepoSpec
from .snippet import build_snippets


def collect_repo_commits(
    repo: RepoSpec,
    *,
    since: str,
    until: str | None,
    remotes_only: bool,
    author_filters: tuple[str, ...],
    include_nonmatching_authors: bool,
    ignore_subject_regex: tuple[str, ...],
    include_file_regex: tuple[str, ...],
    exclude_file_regex: tuple[str, ...],
    context_lines: int,
    max_rendered_lines_per_file: int,
) -> RepoCollection:
    if not repo.path.exists():
        return RepoCollection((), (), (f"{repo.name}: missing repo {repo.path}",))
    args = ["log", f"--since={since}", "--date=iso-strict", "--format=%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%D%x1f%s"]
    if until:
        args.append(f"--until={until}")
    if remotes_only:
        args.append("--remotes")
    else:
        args.append("--all")
    log = _git(repo.path, *args)
    included: list[CommitRecord] = []
    context: list[CommitRecord] = []
    excluded: list[str] = []
    for line in [line for line in log.stdout.splitlines() if line.strip()]:
        sha, short_sha, author_name, author_email, authored_date, refs, subject = line.split("\x1f", 6)
        if any(re.search(pattern, subject, re.IGNORECASE) for pattern in ignore_subject_regex):
            excluded.append(f"{repo.name}: ignored subject {subject}")
            continue
        commit = _commit_record(repo, sha, short_sha, author_name, author_email, authored_date, refs, subject, context_lines, max_rendered_lines_per_file)
        if not _matches_files(commit, include_file_regex, exclude_file_regex):
            continue
        if author_filters and not any(term.lower() in f"{author_name} {author_email}".lower() for term in author_filters):
            if include_nonmatching_authors:
                context.append(replace(commit, context_only=True))
            continue
        included.append(commit)
    ranked = _rank_commits(included)
    ranked_context = _rank_commits(context)
    return RepoCollection(tuple(ranked), tuple(ranked_context), tuple(excluded))


def fetch_repo(repo: RepoSpec, *, fetch_tags: bool) -> tuple[bool, str, str, tuple[str, ...]]:
    args = ["fetch", "--all", "--prune"]
    if fetch_tags:
        args.append("--tags")
    result = _git(repo.path, *args, check=False)
    warnings = ()
    if result.returncode != 0:
        warnings = (f"{repo.name}: fetch failed: {result.stderr.strip()}",)
    return result.returncode == 0, result.stdout, result.stderr, warnings


def _commit_record(
    repo: RepoSpec,
    sha: str,
    short_sha: str,
    author_name: str,
    author_email: str,
    authored_date: str,
    refs: str,
    subject: str,
    context_lines: int,
    max_rendered_lines_per_file: int,
) -> CommitRecord:
    stat = _git(repo.path, "show", "--stat", "--oneline", "--find-renames", "--no-renames", "--format=", sha).stdout.strip()
    changes = _file_changes(repo.path, sha, context_lines, max_rendered_lines_per_file)
    score, reason = _score_commit(changes)
    return CommitRecord(
        id=f"commit:{sha}",
        repo=repo,
        sha=sha,
        short_sha=short_sha,
        author_name=author_name,
        author_email=author_email,
        authored_date=authored_date,
        refs=tuple(item.strip() for item in refs.split(",") if item.strip()),
        subject=subject,
        stat=stat,
        file_changes=changes,
        deterministic_rank=0,
        deterministic_score=score,
        deterministic_reason=reason,
    )


def _file_changes(repo: Path, sha: str, context_lines: int, max_rendered_lines_per_file: int) -> tuple[FileChange, ...]:
    name_status = _git(repo, "diff-tree", "--root", "--no-commit-id", "--name-status", "-r", "-M", sha).stdout
    changes: list[FileChange] = []
    for index, line in enumerate([line for line in name_status.splitlines() if line.strip()]):
        parts = line.split("\t")
        status = parts[0]
        old_path = parts[1] if len(parts) > 1 else None
        new_path = parts[2] if len(parts) > 2 else old_path
        path = new_path or old_path or f"file-{index}"
        file_id = _file_id(path, index)
        patch_result = _git(repo, "show", f"--unified={context_lines}", "--format=", sha, "--", path, check=False)
        patch = patch_result.stdout
        if "\0" in patch:
            changes.append(FileChange(file_id, status, old_path, new_path, None, None, True, (), "binary or non-text file"))
            continue
        snippets = build_snippets(commit_sha=sha, file_id=file_id, file_path=path, patch=patch, context_lines=context_lines)
        rendered_lines = sum(len(snippet.old_rows) + len(snippet.new_rows) for snippet in snippets)
        if rendered_lines > max_rendered_lines_per_file:
            changes.append(FileChange(file_id, status, old_path, new_path, None, None, False, (), "large file omitted"))
            continue
        changes.append(FileChange(file_id, status, old_path, new_path, None, None, False, snippets))
    return tuple(changes)


def _rank_commits(commits: list[CommitRecord]) -> list[CommitRecord]:
    ordered = sorted(commits, key=lambda commit: (-commit.deterministic_score, commit.authored_date, commit.sha))
    return [replace(commit, deterministic_rank=index) for index, commit in enumerate(ordered, start=1)]


def _score_commit(changes: tuple[FileChange, ...]) -> tuple[int, str]:
    snippets = [snippet for change in changes for snippet in change.snippets]
    if not snippets:
        return 10, "metadata-only or omitted file change"
    best = max(snippets, key=lambda snippet: snippet.deterministic_score)
    return best.deterministic_score, best.deterministic_reason


def _matches_files(commit: CommitRecord, include_patterns: tuple[str, ...], exclude_patterns: tuple[str, ...]) -> bool:
    paths = [change.new_path or change.old_path or "" for change in commit.file_changes]
    if include_patterns and not any(re.search(pattern, path) for pattern in include_patterns for path in paths):
        return False
    if exclude_patterns and all(any(re.search(pattern, path) for pattern in exclude_patterns) for path in paths):
        return False
    return True


def _file_id(path: str, index: int) -> str:
    safe = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_").lower()
    return safe or f"file_{index}"


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", "-C", str(repo), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, result.stderr)
    return result
