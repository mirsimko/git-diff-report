from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import click

from .config import load_config, merge_options
from .git_ops import collect_repo_commits, fetch_repo
from .llm_packet import apply_order_to_report, load_order, write_llm_packet
from .model import FetchResult, Report
from .render_html import render_report_html


@click.group()
def main() -> None:
    pass


@main.command()
@click.option("--config", "config_path", type=click.Path(path_type=Path))
@click.option("--repo", "repo_paths", multiple=True, type=click.Path(path_type=Path))
@click.option("--repo-root", type=click.Path(path_type=Path))
@click.option("--since")
@click.option("--until")
@click.option("--author", "authors", multiple=True)
@click.option("--include-nonmatching-authors", is_flag=True)
@click.option("--remotes-only/--all-refs", default=None)
@click.option("--fetch/--no-fetch", "do_fetch", default=None)
@click.option("--fetch-tags/--no-fetch-tags", default=None)
@click.option("--ignore-subject-regex", multiple=True)
@click.option("--include-file", "include_file_regex", multiple=True)
@click.option("--exclude-file", "exclude_file_regex", multiple=True)
@click.option("--context-lines", type=int)
@click.option("--max-rendered-lines-per-file", type=int)
@click.option("--output", required=True, type=click.Path(path_type=Path))
@click.option("--title")
@click.option("--commentary-template", is_flag=True)
@click.option("--llm-packet", type=click.Path(path_type=Path))
@click.option("--apply-order", type=click.Path(path_type=Path))
def render(
    config_path: Path | None,
    repo_paths: tuple[Path, ...],
    repo_root: Path | None,
    since: str | None,
    until: str | None,
    authors: tuple[str, ...],
    include_nonmatching_authors: bool,
    remotes_only: bool | None,
    do_fetch: bool | None,
    fetch_tags: bool | None,
    ignore_subject_regex: tuple[str, ...],
    include_file_regex: tuple[str, ...],
    exclude_file_regex: tuple[str, ...],
    context_lines: int | None,
    max_rendered_lines_per_file: int | None,
    output: Path,
    title: str | None,
    commentary_template: bool,
    llm_packet: Path | None,
    apply_order: Path | None,
) -> None:
    config = load_config(config_path) if config_path else None
    options = merge_options(
        config,
        repo_paths=repo_paths,
        repo_root=repo_root,
        since=since,
        title=title,
        remotes_only=remotes_only,
        fetch=do_fetch,
        fetch_tags=fetch_tags,
        context_lines=context_lines,
        max_rendered_lines_per_file=max_rendered_lines_per_file,
        ignore_subject_regex=ignore_subject_regex,
    )
    fetch_results: list[FetchResult] = []
    included = []
    context = []
    excluded = []
    for repo in options.repos:
        if options.fetch and repo.path.exists():
            ok, stdout, stderr, warnings = fetch_repo(repo, fetch_tags=options.fetch_tags)
            fetch_results.append(FetchResult(repo, ok, stdout, stderr, warnings))
        result = collect_repo_commits(
            repo,
            since=options.since,
            until=until,
            remotes_only=options.remotes_only,
            author_filters=authors,
            include_nonmatching_authors=include_nonmatching_authors,
            ignore_subject_regex=options.ignore_subject_regex,
            include_file_regex=include_file_regex,
            exclude_file_regex=exclude_file_regex,
            context_lines=options.context_lines,
            max_rendered_lines_per_file=options.max_rendered_lines_per_file,
        )
        included.extend(result.included_commits)
        context.extend(result.context_commits)
        excluded.extend(result.excluded_summary)
    report = Report(
        title=options.title,
        generated_at=datetime.now(timezone.utc).isoformat(),
        since=options.since,
        until=until,
        repos=options.repos,
        fetch_results=tuple(fetch_results),
        included_commits=tuple(included),
        context_commits=tuple(context),
        excluded_summary=tuple(excluded),
        author_filters=authors,
    )
    if llm_packet:
        write_llm_packet(report, llm_packet)
    applied = None
    if apply_order:
        report = apply_order_to_report(report, apply_order)
        applied = load_order(apply_order)
    output.write_text(render_report_html(report, commentary_template=commentary_template, applied_order=applied), encoding="utf-8")
