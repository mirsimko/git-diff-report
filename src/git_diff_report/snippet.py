from __future__ import annotations

import re
from dataclasses import replace

from .model import DiffRow, DiffSnippet

HUNK_RE = re.compile(r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@")


def build_snippets(
    *,
    commit_sha: str,
    file_id: str,
    file_path: str,
    patch: str,
    context_lines: int,
) -> tuple[DiffSnippet, ...]:
    snippets: list[DiffSnippet] = []
    current_header: str | None = None
    old_start = old_count = new_start = new_count = 0
    old_lineno = new_lineno = 0
    old_rows: list[DiffRow] = []
    new_rows: list[DiffRow] = []
    old_excerpt: list[str] = []
    new_excerpt: list[str] = []

    def flush() -> None:
        if current_header is None:
            return
        snippet = DiffSnippet(
            id=f"snippet:{commit_sha}:{file_id}:{len(snippets)}",
            commit_sha=commit_sha,
            file_id=file_id,
            file_path=file_path,
            hunk_header=current_header,
            old_start=old_start,
            old_count=old_count,
            new_start=new_start,
            new_count=new_count,
            old_rows=tuple(old_rows),
            new_rows=tuple(new_rows),
            old_excerpt="\n".join(old_excerpt[:80]),
            new_excerpt="\n".join(new_excerpt[:80]),
            deterministic_score=0,
            deterministic_reason="unscored",
        )
        snippets.append(score_snippet(snippet))

    for line in patch.splitlines():
        match = HUNK_RE.match(line)
        if match:
            flush()
            current_header = match.group(0)
            old_start = int(match.group("old_start"))
            old_count = int(match.group("old_count") or "1")
            new_start = int(match.group("new_start"))
            new_count = int(match.group("new_count") or "1")
            old_lineno = old_start
            new_lineno = new_start
            old_rows = []
            new_rows = []
            old_excerpt = []
            new_excerpt = []
            continue
        if current_header is None:
            continue
        prefix = line[:1]
        text = line[1:] if prefix in {" ", "+", "-"} else line
        if prefix == "-":
            old_rows.append(DiffRow(old_lineno, None, text, "delete"))
            old_excerpt.append(text)
            old_lineno += 1
        elif prefix == "+":
            new_rows.append(DiffRow(None, new_lineno, text, "insert"))
            new_excerpt.append(text)
            new_lineno += 1
        else:
            old_rows.append(DiffRow(old_lineno, None, text, "equal"))
            new_rows.append(DiffRow(None, new_lineno, text, "equal"))
            old_excerpt.append(text)
            new_excerpt.append(text)
            old_lineno += 1
            new_lineno += 1
    flush()
    return tuple(snippets)


def score_snippet(snippet: DiffSnippet) -> DiffSnippet:
    path = snippet.file_path.lower()
    text = f"{snippet.old_excerpt}\n{snippet.new_excerpt}".lower()
    if path.startswith("environments/") or path.startswith("components/") or path.endswith((".yml", ".yaml")):
        return replace(snippet, deterministic_score=90, deterministic_reason="environment or runtime configuration")
    if path.endswith("pyproject.toml") or path.endswith("uv.lock") or "version" in text:
        return replace(snippet, deterministic_score=85, deterministic_reason="dependency or package configuration")
    if path.startswith("tests/") or "/test_" in path:
        return replace(snippet, deterministic_score=55, deterministic_reason="test coverage")
    if path.endswith((".py", ".ts", ".js", ".sh")):
        return replace(snippet, deterministic_score=75, deterministic_reason="source code")
    if path.startswith("docs/") or path.endswith(".md"):
        return replace(snippet, deterministic_score=30, deterministic_reason="documentation")
    return replace(snippet, deterministic_score=45, deterministic_reason="general file change")
