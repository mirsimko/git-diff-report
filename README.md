# git-diff-report

`git-diff-report` generates self-contained HTML reports for Git changes across one or more local repositories. The Python CLI owns deterministic Git facts, snippet extraction, JSON packets, and rendering. A Codex skill can then rank commits/snippets and add commentary through an order JSON file.

## Install And Test

```bash
uv sync --extra dev
uv run --extra dev pytest
```

## Basic Usage

HTML output is split across files: `--output /tmp/report.html` writes a lightweight index page, and commit-level diff pages are written under `/tmp/report_files/`.

```bash
uv run --extra dev git-diff-report render \
  --repo /path/to/repo \
  --since "2026-05-11 00:00" \
  --all-refs \
  --no-fetch \
  --output /tmp/report.html \
  --commentary-template \
  --llm-packet /tmp/report.llm.json
```

With a config file:

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --author "Simon Sefcik" \
  --include-nonmatching-authors \
  --output /tmp/ai3d-report.html \
  --commentary-template \
  --llm-packet /tmp/ai3d-report.llm.json
```

Apply Codex-authored ordering and commentary:

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/ai3d-report.html \
  --apply-order /tmp/ai3d-report.order.json
```

## Responsibilities

- CLI: local Git subprocess collection, deterministic ranking, snippet IDs, fetch warnings, LLM packet JSON, and offline HTML.
- Codex skill: importance ordering, overall summary, commit commentary, and snippet commentary based only on IDs/facts from the packet.

The CLI does not call LLM APIs and does not clone or mutate target repositories beyond optional `git fetch`.
