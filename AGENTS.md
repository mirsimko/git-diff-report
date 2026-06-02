Follow `docs/plan-git-diff-report-python-cli-codex-skill.md` as the product contract unless a newer issue or user instruction supersedes it.

## Project Structure

- `pyproject.toml` defines the package, build backend, Python requirement, and `git-diff-report` console script.
- `src/git_diff_report/` contains the Python package. Current modules include `cli.py`, `config.py`, `git_ops.py`, `llm_packet.py`, `model.py`, `render_html.py`, and `snippet.py`.
- `examples/` contains TOML configs, including `examples/ai3d-lanefinder.toml`.
- `skill/git-diff-report/` contains the Codex skill package. Keep it aligned with the CLI behavior.

## Build And Test Commands

Use `uv` for local work:

```bash
uv sync --extra dev
uv run --extra dev git-diff-report --help
uv run --extra dev pytest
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

- Preserve exact Git metadata: repository name/path, SHA, author, dates, refs, subject, stats, file paths, binary status, warnings, deterministic ranks, stable commit IDs, file IDs, and snippet IDs.
- Treat target repositories as read-only except for the selected report output path. Fetch/tag warnings should be captured and surfaced, not hidden.
- Prefer small typed dataclasses or equivalent structured models for records that cross module boundaries.
- Keep rendering self-contained and offline. HTML output should not depend on external network assets. The report index and sibling `<output-stem>_files/` commit pages should be generated together.

