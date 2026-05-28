# Repository Guidance

## Scope

This repository is a Python 3.11+ CLI plus Codex skill for generating deterministic HTML reports from Git diffs across local repositories. The CLI owns fact collection, snippet extraction, LLM packet JSON, HTML rendering, and exact Git metadata. The Codex skill owns interpretation: summaries, importance ordering, and commentary applied through an order JSON file.

Follow `docs/plan-git-diff-report-python-cli-codex-skill.md` as the product contract unless a newer issue or user instruction supersedes it.

## Project Structure

- `pyproject.toml` defines the package, build backend, Python requirement, and `git-diff-report` console script.
- `src/git_diff_report/` contains the Python package. Current modules include `cli.py`, `config.py`, `git_ops.py`, `llm_packet.py`, `model.py`, `render_html.py`, and `snippet.py`.
- `tests/` contains pytest tests. Add focused tests next to behavior changes.
- `docs/plan-git-diff-report-python-cli-codex-skill.md` records the intended CLI surface, data model, config format, and skill responsibilities.
- `examples/` contains TOML configs, including `examples/ai3d-lanefinder.toml`.
- `skill/git-diff-report/` contains the Codex skill package. Keep it aligned with the CLI behavior.

## Build And Test Commands

Use `uv` for local work:

```bash
uv sync --extra dev
uv run --extra dev git-diff-report --help
uv run --extra dev pytest
```

Useful narrower commands:

```bash
uv run --extra dev pytest tests/test_config.py
uv run --extra dev pytest tests/test_git_ops.py
uv run --extra dev pytest tests/test_render_html.py
```

Typical report generation workflow:

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --commentary-template \
  --llm-packet /tmp/report.llm.json
```

Apply Codex-authored ordering and commentary with:

```bash
uv run --extra dev git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --apply-order /tmp/report.order.json
```

## Coding Expectations

- Keep deterministic CLI code independent from LLM calls. The Python package should collect Git facts and render artifacts without calling model APIs.
- Preserve exact Git metadata: repository name/path, SHA, author, dates, refs, subject, stats, file paths, binary status, warnings, deterministic ranks, stable commit IDs, file IDs, and snippet IDs.
- Treat target repositories as read-only except for the selected report output path. Fetch/tag warnings should be captured and surfaced, not hidden.
- Prefer small typed dataclasses or equivalent structured models for records that cross module boundaries.
- Keep rendering self-contained and offline. HTML output should not depend on external network assets. The report index and sibling `<output-stem>_files/` commit pages should be generated together.
- Use `subprocess` carefully for Git operations: pass argument lists, set working directories explicitly, and report command failures with enough context to diagnose them.
- Keep ranking deterministic in the CLI. LLM reordering and commentary should happen through the skill workflow using `--llm-packet` output and `--apply-order` input.
- Add tests next to behavior changes. For Git behavior, use temporary repositories or subprocess fakes instead of depending on the developer's local repos.
- Do not introduce broad formatting churn. Keep edits scoped to the feature or fix being requested.

## Collaboration Notes

- Other agents or people may be editing this repository. Before changing files, inspect the current contents and avoid reverting unrelated work.
- If a file already has uncommitted changes that are not yours, preserve them and layer only the requested change.
- For tasks that touch the Codex skill, keep `skill/git-diff-report/SKILL.md` aligned with the CLI behavior and avoid making the skill the source of factual Git data.
