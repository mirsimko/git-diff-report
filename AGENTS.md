# Repository Guidance

## Scope

This repository is planned as a Python 3.11+ CLI plus Codex skill for generating deterministic HTML reports from Git diffs across local repositories. The CLI owns fact collection, JSON/HTML rendering, and exact Git metadata. The Codex skill owns interpretation: summaries, importance ordering, and commentary over the deterministic packet.

Follow `docs/plan-git-diff-report-python-cli-codex-skill.md` as the product contract unless a newer issue or user instruction supersedes it.

## Project Structure

- `pyproject.toml` defines the package, build backend, Python requirement, and `git-diff-report` console script.
- `src/git_diff_report/` contains the Python package. The current entry point is skeletal; planned modules include `cli.py`, `config.py`, `git_ops.py`, `model.py`, `render_html.py`, `render_json.py`, `ranking.py`, and `syntax.py`.
- `tests/` contains pytest tests. Several files may be placeholders early in development; add focused tests as behavior lands.
- `docs/plan-git-diff-report-python-cli-codex-skill.md` records the intended CLI surface, data model, config format, and skill responsibilities.
- Planned but not necessarily present yet: `examples/` for TOML configs and `skill/git-diff-report/` for the Codex skill package.

## Build And Test Commands

Use `uv` for local work:

```bash
uv sync
uv run git-diff-report --help
uv run pytest
```

Useful narrower commands:

```bash
uv run pytest tests/test_config.py
uv run pytest tests/test_git_ops.py
uv run pytest tests/test_render_html.py
```

If dev dependencies are added under an optional `dev` extra, prefer:

```bash
uv sync --extra dev
uv run --extra dev pytest
```

## Coding Expectations

- Keep deterministic CLI code independent from LLM calls. The Python package should collect Git facts and render artifacts without calling model APIs.
- Preserve exact Git metadata: repository name/path, SHA, author, dates, refs, subject, stats, file paths, binary status, warnings, and deterministic ranks.
- Treat target repositories as read-only except for the selected report output path. Fetch/tag warnings should be captured and surfaced, not hidden.
- Prefer small typed dataclasses or equivalent structured models for records that cross module boundaries.
- Keep rendering self-contained and offline. HTML output should not depend on external network assets.
- Use `subprocess` carefully for Git operations: pass argument lists, set working directories explicitly, and report command failures with enough context to diagnose them.
- Keep ranking deterministic in the CLI. LLM reordering should happen through the skill workflow using generated JSON or packet data.
- Add tests next to behavior changes. For Git behavior, use temporary repositories or subprocess fakes instead of depending on the developer's local repos.
- Do not introduce broad formatting churn. Keep edits scoped to the feature or fix being requested.

## Collaboration Notes

- Other agents or people may be editing this repository. Before changing files, inspect the current contents and avoid reverting unrelated work.
- If a file already has uncommitted changes that are not yours, preserve them and layer only the requested change.
- For tasks that touch the Codex skill, keep `skill/git-diff-report/SKILL.md` aligned with the CLI behavior and avoid making the skill the source of factual Git data.
