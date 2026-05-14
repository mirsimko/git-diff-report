from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

from .model import RepoSpec


@dataclass(frozen=True)
class Config:
    title: str | None
    repo_root: Path | None
    default_since: str | None
    repos: tuple[RepoSpec, ...]
    remotes_only: bool
    fetch: bool
    fetch_tags: bool
    context_lines: int
    max_rendered_lines_per_file: int
    ignore_subject_regex: tuple[str, ...]


@dataclass(frozen=True)
class ResolvedOptions:
    title: str
    since: str
    repos: tuple[RepoSpec, ...]
    remotes_only: bool
    fetch: bool
    fetch_tags: bool
    context_lines: int
    max_rendered_lines_per_file: int
    ignore_subject_regex: tuple[str, ...]


def load_config(path: Path) -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    repo_root = Path(raw["repo_root"]).expanduser() if raw.get("repo_root") else None
    repos = tuple(_repo_spec(item, repo_root, path.parent) for item in raw.get("repos", []))
    return Config(
        title=raw.get("title"),
        repo_root=repo_root,
        default_since=raw.get("default_since"),
        repos=repos,
        remotes_only=bool(raw.get("remotes_only", True)),
        fetch=bool(raw.get("fetch", True)),
        fetch_tags=bool(raw.get("fetch_tags", True)),
        context_lines=int(raw.get("context_lines", 4)),
        max_rendered_lines_per_file=int(raw.get("max_rendered_lines_per_file", 5000)),
        ignore_subject_regex=tuple(raw.get("ignore_subject_regex", ("t3 checkpoint",))),
    )


def _repo_spec(item: dict[str, Any], repo_root: Path | None, config_dir: Path) -> RepoSpec:
    path = Path(item["path"]).expanduser()
    if not path.is_absolute():
        path = (repo_root or config_dir) / path
    return RepoSpec(str(item.get("name") or path.name), path)


def merge_options(
    config: Config | None,
    *,
    repo_paths: tuple[Path, ...],
    repo_root: Path | None,
    since: str | None,
    title: str | None,
    remotes_only: bool | None,
    fetch: bool | None,
    fetch_tags: bool | None,
    context_lines: int | None,
    max_rendered_lines_per_file: int | None,
    ignore_subject_regex: tuple[str, ...],
) -> ResolvedOptions:
    base = config or Config(None, None, None, (), True, True, True, 4, 5000, ("t3 checkpoint",))
    root = repo_root or base.repo_root
    repos = tuple(_adhoc_repo(path, root) for path in repo_paths) if repo_paths else base.repos
    resolved_since = since or base.default_since
    if not resolved_since:
        raise ValueError("--since is required unless config provides default_since")
    return ResolvedOptions(
        title=title or base.title or "Git Diff Report",
        since=resolved_since,
        repos=repos,
        remotes_only=base.remotes_only if remotes_only is None else remotes_only,
        fetch=base.fetch if fetch is None else fetch,
        fetch_tags=base.fetch_tags if fetch_tags is None else fetch_tags,
        context_lines=base.context_lines if context_lines is None else context_lines,
        max_rendered_lines_per_file=base.max_rendered_lines_per_file if max_rendered_lines_per_file is None else max_rendered_lines_per_file,
        ignore_subject_regex=ignore_subject_regex or base.ignore_subject_regex,
    )


def _adhoc_repo(path: Path, repo_root: Path | None) -> RepoSpec:
    expanded = path.expanduser()
    if not expanded.is_absolute() and repo_root:
        expanded = repo_root / expanded
    return RepoSpec(expanded.name, expanded)
