---
name: git-diff-report
description: Generate local multi-repo Git diff HTML reports, then apply Codex ranking and commentary through an LLM order JSON file.
---

# Git Diff Report

Use this skill when the user asks for a report of local Git changes across one or more repositories.

## Workflow

1. Confirm the repo config, ad hoc repos, author filters, and time window.
2. Run the deterministic CLI with `--commentary-template` and `--llm-packet`.
3. Read the generated `report.llm.json`.
4. Rank commits by practical importance without inventing commits or metadata.
5. Rank every snippet within each commit. Do not drop snippets.
6. Write `report.order.json` with `overall_summary_html`, `commit_order`, `commit_commentary`, `snippet_order`, and `snippet_commentary`.
7. Re-run the CLI with `--apply-order report.order.json`.
8. Inspect the generated index HTML plus the sibling `<output-stem>_files/` commit pages for fetch warnings, self-contained CSS, Pygments spans, narrow line-number columns, working links, and inserted commentary.

## Commands

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --commentary-template \
  --llm-packet /tmp/report.llm.json
```

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --apply-order /tmp/report.order.json
```

The output path is the lightweight index. Commit-level diff pages are generated next to it in `/tmp/report_files/`.

## Ranking Rules

Prefer runtime and pipeline behavior, dependencies, public config/API surface, and core algorithm changes over tests, docs, pure renames, or generated artifacts.

Fetch failures mean the report may be incomplete. Tag conflicts are warnings, not proof that branch refs are stale. T3 checkpoint commits stay ignored unless the user explicitly asks for them.
