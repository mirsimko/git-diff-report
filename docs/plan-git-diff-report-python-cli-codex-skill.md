# Plan: `git-diff-report` Python CLI + Codex Skill

## Summary

Create a new standalone repo at:

`~/dev/git-diff-report`

The repo will provide:

1. A deterministic Python CLI that collects Git changes across multiple local repos and renders a self-contained HTML report.
2. A Codex skill that uses the CLI, then applies LLM judgment to:
   - write the overall summary,
   - rank commits by importance,
   - rank individual diff snippets/files inside each commit by importance,
   - add commentary to the ranked diffs.

The CLI will own facts and rendering. The LLM will own interpretation and ordering decisions, while preserving exact Git metadata.

Printing Press is installed at `/home/miro/go/bin/printing-press`, but v1 should not use it. It is better suited for generating Go/Cobra-style API CLIs. This tool’s core is local Git subprocess work, `difflib`, and Pygments HTML rendering, so Python is the more direct fit. Printing Press can remain a future option if we later want a generated Go/MCP CLI surface.

## Goals

- Make this Bitbucket/Git diff review task repeatable.
- Keep the deterministic parts testable and independent from any LLM.
- Let the LLM reorder both commits and individual diff snippets by importance.
- Produce one offline HTML file with side-by-side syntax-highlighted diffs.
- Work across arbitrary local Git repos, not only LaneFinder.
- Support config-file driven repo sets plus ad hoc CLI paths.
- Report fetch/tag warnings explicitly.

## Non-Goals

- No direct Bitbucket REST API in v1.
- No direct LLM API calls from the CLI.
- No Printing Press generated CLI in v1.
- No web server.
- No automatic cloning of repos.
- No automatic commit/push of generated reports.
- No mutation of target repos except writing the selected output file.

## Repository Layout

```text
~/dev/git-diff-report/
├── pyproject.toml
├── README.md
├── src/
│   └── git_diff_report/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── git_ops.py
│       ├── model.py
│       ├── render_html.py
│       ├── render_json.py
│       ├── ranking.py
│       └── syntax.py
├── tests/
│   ├── test_config.py
│   ├── test_git_ops.py
│   ├── test_render_html.py
│   ├── test_render_json.py
│   └── test_ranking.py
├── examples/
│   └── ai3d-lanefinder.toml
└── skill/
    └── git-diff-report/
        ├── SKILL.md
        ├── agents/
        │   └── openai.yaml
        └── references/
            └── commentary.md
```

## Dependencies

Use `uv`.

`pyproject.toml`:

```toml
[project]
name = "git-diff-report"
version = "0.1.0"
description = "Generate self-contained HTML reports for Git diffs across multiple repositories"
requires-python = ">=3.11"
dependencies = [
    "click>=8.1",
    "pygments>=2.20",
    "tomli>=2.0; python_version < '3.11'",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-subprocess>=1.5",
]

[project.scripts]
git-diff-report = "git_diff_report.cli:main"
```

## CLI Interface

Primary command:

```bash
git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html
```

Options:

```text
--config PATH
--repo PATH                         repeatable
--repo-root PATH
--since DATE
--until DATE
--author TEXT                       repeatable
--include-nonmatching-authors
--remotes-only / --all-refs         default: --remotes-only
--fetch / --no-fetch                default: --fetch
--fetch-tags / --no-fetch-tags      default: --fetch-tags
--ignore-subject-regex REGEX        repeatable
--include-file REGEX                repeatable
--exclude-file REGEX                repeatable
--context-lines INTEGER             default: 4
--max-rendered-lines-per-file INT   default: 5000
--output PATH                       required
--title TEXT
--commentary-template
--json-summary PATH
```

Default ignored subject regex:

```text
t3 checkpoint
```

## Config File Format

Example `examples/ai3d-lanefinder.toml`:

```toml
title = "AI3D Git Diff Report"
repo_root = "/home/miro/dev"
default_since = "monday 00:00"
remotes_only = true
fetch = true
fetch_tags = true
context_lines = 4
max_rendered_lines_per_file = 5000

ignore_subject_regex = [
  "t3 checkpoint",
]

[[repos]]
name = "LaneFinder"
path = "3dai.lanefinder"

[[repos]]
name = "Step 1 trajectorydetect"
path = "3dai.iolabs.pointcloud.trajectorydetect"

[[repos]]
name = "Step 2 trajectoryfilter"
path = "3dai.iolabs.pointcloud.trajectoryfilter"

[[repos]]
name = "Step 3 segmentationtrajectory"
path = "3dai.iolabs.pointcloud.segmentationtrajectory"

[[repos]]
name = "Step 4 filteringsurface"
path = "3dai.iolabs.pointcloud.filteringsurface"

[[repos]]
name = "Step 5 filteringintensity"
path = "3dai.iolabs.pointcloud.filteringintensity"

[[repos]]
name = "Step 6 filteringclusters"
path = "3dai.iolabs.pointcloud.filteringclusters"

[[repos]]
name = "Step 7 modellinglines"
path = "3dai.iolabs.pointcloud.modellinglines"

[[repos]]
name = "Orchestrator"
path = "3dai.iolabs.orchestrator"
```

## Data Model

```python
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
class CommitRecord:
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

@dataclass(frozen=True)
class FileChange:
    status: str
    old_path: str | None
    new_path: str | None
    old_lines: tuple[str, ...] | None
    new_lines: tuple[str, ...] | None
    binary: bool
    rendered_line_count: int
    deterministic_rank: int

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
```

## Git Operations

Implement `git_ops.py` with subprocess calls.

Commands:

```bash
git -C <repo> fetch --all --prune --tags
git -C <repo> log --since=<since> --until=<until> --remotes --format=...
git -C <repo> diff-tree --no-commit-id --name-status -r -M <sha>
git -C <repo> show --stat --oneline --find-renames <sha>
git -C <repo> show <rev>:<path>
git -C <repo> rev-list --parents -n 1 <sha>
```

Failure behavior:

- Missing repo: warning and skip.
- Fetch failure: warning and continue with current refs.
- Tag conflict: warning, not fatal.
- Binary/non-UTF-8 file: omit side-by-side text, show note.
- Deleted/added files: empty side on old/new.
- Merge commits: first parent only in v1.

## Deterministic Ranking

The CLI provides an initial deterministic rank for commits and file snippets.

Commit score signals:

1. Runtime/deployment/config:
   - environment YAML
   - pipeline/component YAML
   - `pyproject.toml`
   - lockfiles
2. Source code:
   - `.py`, `.ts`, `.js`, `.sh`
3. Tests:
   - `tests/`
   - `test_*.py`
4. Docs/plans:
   - `.md`
   - `docs/`
5. Pure rename/no content change
6. Huge generated artifacts:
   - large JSON
   - Excalidraw
   - lockfile-only churn

File snippet score signals:

1. Changed runtime package versions or environment references.
2. Public config keys, CLI flags, schema fields.
3. Core algorithm/source code changes.
4. Tests proving new behavior.
5. Documentation explaining behavior.
6. Generated or large artifact data.

Expose:

```python
def rank_commits(commits: Iterable[CommitRecord]) -> list[CommitRecord]
def rank_file_changes(commit: CommitRecord) -> tuple[FileChange, ...]
```

The HTML must clearly label this as deterministic initial order.

## LLM-Based Ordering and Commentary

The Codex skill must be responsible for final importance ordering.

The workflow is:

1. CLI generates deterministic HTML and optional JSON summary.
2. Codex reads the deterministic summary and# Plan: `git-diff-report` CLI + Codex Skill

## Summary

Create a standalone repo at:

`~/dev/git-diff-report`

The repo will provide a deterministic Python CLI for collecting Git changes across multiple local repos and rendering a self-contained HTML report. A Codex skill will sit on top of the CLI and handle the interpretive layer: ranking commits and individual diff snippets by importance, writing the overall summary, and adding commentary.

Printing Press is installed at `/home/miro/go/bin/printing-press`, but v1 should not use it as the implementation path. It is more useful for generated Go/Cobra/API-style CLIs. This tool is better served by Python because it needs local Git subprocess handling, `difflib`, Pygments, filesystem path handling, and fast fixture-based tests.

## Goals

- Make this report repeatable without ad hoc scripts in LaneFinder.
- Keep Git extraction and HTML rendering deterministic.
- Let the LLM order commits and diff snippets by importance.
- Let the LLM write commentary, but prevent it from inventing Git facts.
- Generate one self-contained offline HTML file.
- Support arbitrary local Git repos through config and CLI args.
- Support Bitbucket-style workflows with fetch warnings and tag conflict reporting.

## Non-Goals

- No Bitbucket REST API in v1.
- No direct LLM API calls inside the CLI.
- No Printing Press-generated Go CLI in v1.
- No web server or interactive UI.
- No automatic commits or pushes.
- No cloning remote repos in v1.

## Repo Layout

```text
~/dev/git-diff-report/
├── pyproject.toml
├── README.md
├── src/git_diff_report/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── git_ops.py
│   ├── model.py
│   ├── llm_packet.py
│   ├── render_html.py
│   ├── render_patch.py
│   ├── snippet.py
│   └── syntax.py
├── tests/
│   ├── test_config.py
│   ├── test_git_ops.py
│   ├── test_llm_packet.py
│   ├── test_render_html.py
│   └── test_snippet.py
├── examples/
│   └── ai3d-lanefinder.toml
└── skill/git-diff-report/
    ├── SKILL.md
    ├── agents/openai.yaml
    └── references/commentary.md
```

## Dependencies

```toml
[project]
name = "git-diff-report"
version = "0.1.0"
description = "Generate self-contained HTML reports for Git diffs across multiple repositories"
requires-python = ">=3.11"
dependencies = [
    "click>=8.1",
    "pygments>=2.20",
    "tomli>=2.0; python_version < '3.11'",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-subprocess>=1.5",
]

[project.scripts]
git-diff-report = "git_diff_report.cli:main"
```

## CLI Interface

Primary command:

```bash
git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --commentary-template \
  --llm-packet /tmp/report.llm.json
```

Options:

```text
--config PATH
--repo PATH                    repeatable ad hoc repo path
--repo-root PATH               base path for relative repos in config
--since DATE                   required unless config provides default_since
--until DATE
--author TEXT                  repeatable author filter
--include-nonmatching-authors  include context commits by other authors
--remotes-only / --all-refs    default: --remotes-only
--fetch / --no-fetch           default: --fetch
--fetch-tags / --no-fetch-tags default: --fetch-tags
--ignore-subject-regex REGEX   repeatable; default includes "t3 checkpoint"
--output PATH                  required HTML output
--title TEXT
--context-lines INTEGER        default: 4
--max-rendered-lines-per-file INTEGER default: 5000
--include-file REGEX           repeatable allowlist
--exclude-file REGEX           repeatable denylist
--commentary-template          add patchable commentary placeholders
--llm-packet PATH              write machine-readable packet for Codex ranking/commentary
--apply-order PATH             optional JSON ordering/commentary file produced by Codex
```

## Config Format

`examples/ai3d-lanefinder.toml`:

```toml
title = "AI3D Git Diff Report"
repo_root = "/home/miro/dev"
default_since = "monday 00:00"
remotes_only = true
fetch = true
fetch_tags = true
context_lines = 4
max_rendered_lines_per_file = 5000

ignore_subject_regex = [
  "t3 checkpoint",
]

[[repos]]
name = "LaneFinder"
path = "3dai.lanefinder"

[[repos]]
name = "Step 1 trajectorydetect"
path = "3dai.iolabs.pointcloud.trajectorydetect"

[[repos]]
name = "Step 2 trajectoryfilter"
path = "3dai.iolabs.pointcloud.trajectoryfilter"

[[repos]]
name = "Step 3 segmentationtrajectory"
path = "3dai.iolabs.pointcloud.segmentationtrajectory"

[[repos]]
name = "Step 4 filteringsurface"
path = "3dai.iolabs.pointcloud.filteringsurface"

[[repos]]
name = "Step 5 filteringintensity"
path = "3dai.iolabs.pointcloud.filteringintensity"

[[repos]]
name = "Step 6 filteringclusters"
path = "3dai.iolabs.pointcloud.filteringclusters"

[[repos]]
name = "Step 7 modellinglines"
path = "3dai.iolabs.pointcloud.modellinglines"

[[repos]]
name = "Orchestrator"
path = "3dai.iolabs.orchestrator"
```

## Data Model

```python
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
class CommitRecord:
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

@dataclass(frozen=True)
class DiffSnippet:
    id: str
    commit_sha: str
    file_id: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    old_rows: tuple[DiffRow, ...]
    new_rows: tuple[DiffRow, ...]
    deterministic_score: int
    deterministic_reason: str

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
```

## LLM Ordering and Commentary

The CLI must emit an LLM packet when `--llm-packet` is supplied.

`report.llm.json` shape:

```json
{
  "report_title": "...",
  "time_window": {"since": "...", "until": null},
  "facts": {
    "repos_checked": [],
    "fetch_warnings": [],
    "author_filters": []
  },
  "commits": [
    {
      "id": "commit:<sha>",
      "repo": "...",
      "sha": "...",
      "author": "...",
      "date": "...",
      "subject": "...",
      "stat": "...",
      "deterministic_rank": 1,
      "snippets": [
        {
          "id": "snippet:<sha>:<file_id>:<hunk_index>",
          "file": "...",
          "hunk_header": "@@ ... @@",
          "deterministic_score": 80,
          "deterministic_reason": "deployment environment file",
          "old_excerpt": "...",
          "new_excerpt": "..."
        }
      ]
    }
  ]
}
```

The Codex skill uses this packet to produce `report.order.json`:

```json
{
  "overall_summary_html": "<p>...</p>",
  "commit_order": ["commit:<sha>", "..."],
  "commit_commentary": {
    "commit:<sha>": "<ul><li>...</li></ul>"
  },
  "snippet_order": {
    "commit:<sha>": [
      "snippet:<sha>:<file_id>:0",
      "snippet:<sha>:<file_id>:3"
    ]
  },
  "snippet_commentary": {
    "snippet:<sha>:<file_id>:0": "<p>...</p>"
  }
}
```

Then the CLI can re-render with:

```bash
git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --output /tmp/report.html \
  --apply-order /tmp/report.order.json
```

This creates a clean separation:

- CLI: facts, snippets, HTML.
- LLM/Codex skill: importance ordering and commentary.
- CLI final render: applies LLM ordering safely by ID.

## Snippet Ordering Rules

The CLI provides deterministic initial scores, but the LLM may override order.

The skill must rank snippets by:

1. Pipeline/runtime behavior changes.
2. Dependency/environment/version changes.
3. Public API/config surface changes.
4. Core algorithm changes.
5. Test coverage that validates new behavior.
6. Documentation that explains active behavior.
7. Plans/design docs.
8. Pure renames/moves.
9. Generated or huge artifacts.

The LLM must not drop snippets. It may group low-importance snippets under “Lower-impact snippets” but all rendered snippets remain present.

## HTML Rendering

Requirements:

- Self-contained HTML.
- Embedded CSS.
- Pygments syntax highlighting.
- Side-by-side hunk tables.
- Explicit `colgroup`.
- `42px` line-number columns.
- Code columns split remaining width.
- Hunk-only rendering with configurable context.
- Fetch warnings visible.
- Repos with no matching commits visible.
- Commentary placeholders visible when requested.
- LLM-applied order visible when `--apply-order` is used.

Each snippet should render as:

```html
<section class="snippet" id="snippet-...">
  <h5>Importance #1: file.py @@ ... @@</h5>
  <div class="snippet-commentary">...</div>
  <table class="sdiff">...</table>
</section>
```

## Git Behavior

Use subprocess, not GitPython.

Commands:

```bash
git -C <repo> fetch --all --prune --tags
git -C <repo> log --since=<since> --remotes --format=...
git -C <repo> diff-tree --no-commit-id --name-status -r -M <sha>
git -C <repo> show --stat --oneline --find-renames <sha>
git -C <repo> show <rev>:<path>
```

Failure handling:

- Missing repo path: warning and skip.
- Fetch failure: warning and continue with existing refs.
- Tag conflict: warning and continue.
- Binary/non-UTF-8 file: omit text diff with explicit note.
- Added/deleted files: empty old/new side.
- Merge commits: first parent by default.

## Deterministic Ranking

Before LLM ordering, score commits and snippets with a heuristic.

High scores:

- `components/*.yml`
- `environments/**/*.yml`
- `pyproject.toml`
- `uv.lock`
- runtime scripts
- package source code

Medium scores:

- tests
- config docs
- workflow scripts

Low scores:

- docs/plans
- Excalidraw
- pure renames
- generated files

Expose:

```python
def score_commit(commit: CommitRecord) -> RankedCommit
def score_snippet(snippet: DiffSnippet) -> RankedSnippet
```

## Codex Skill

Create `skill/git-diff-report/SKILL.md`.

Core workflow:

1. Confirm input repos/config/time window.
2. Run the CLI with `--llm-packet` and `--commentary-template`.
3. Read `report.llm.json`.
4. Rank commits by importance.
5. Rank snippets within each commit by importance.
6. Write `report.order.json`.
7. Re-run the CLI with `--apply-order`.
8. Inspect the final HTML for:
   - fetch warnings
   - no external dependencies
   - Pygments spans
   - narrow line-number columns
   - commentary present
9. Report output path and any caveats.

Skill rules:

- Do not invent commits.
- Do not claim Bitbucket completeness if fetch failed for branch refs.
- Tag conflict is a warning, not proof branch refs are stale.
- Separate matching-author commits from context commits by other authors.
- Call out duplicate/cherry-picked patches.
- Keep generated/huge artifacts lower unless they affect runtime behavior.
- Ignore T3 checkpoint commits unless user explicitly asks for local checkpoint refs.

## Printing Press Decision

Do not use Printing Press in v1.

Rationale:

- The target CLI is local Git/filesystem-heavy, not API-driven.
- Python has direct high-quality libraries for `difflib`, Pygments, TOML, and subprocess handling.
- Tests are simpler with Python fixture repos.
- Printing Press remains a future option if the tool later needs:
  - a Go/Cobra CLI surface
  - MCP wrapping
  - a generated CLI from a formal command spec

Add a `docs/future.md` note only if documentation is wanted later. Do not create it in v1.

## Tests

### `test_config.py`

- Config loads.
- Relative paths resolve under `repo_root`.
- CLI args override config.
- Author filters parse.
- Missing repo is runtime warning, not config parse failure.

### `test_git_ops.py`

Use temporary Git repos.

- Commit since date discovered.
- Remote-only mode works.
- Author filter works.
- T3 checkpoint subject ignored.
- Rename detected.
- Added file renders empty old side.
- Deleted file renders empty new side.
- Binary file omitted.
- Fetch failure captured as warning.

### `test_snippet.py`

- Hunk snippets get stable IDs.
- Snippets preserve file path and hunk header.
- Large file threshold omits rendering but keeps metadata.
- Deterministic score prioritizes environment/config/source changes.

### `test_llm_packet.py`

- Packet includes all commit and snippet IDs.
- Packet contains enough old/new excerpt text for LLM ranking.
- Packet excludes raw huge file contents over threshold.
- `report.order.json` validation rejects unknown commit/snippet IDs.
- Missing snippet IDs fall back to deterministic order.

### `test_render_html.py`

- HTML is self-contained.
- No CDN links.
- Pygments spans appear.
- `<col class="lncol">` exists.
- Applied commit order changes section order.
- Applied snippet order changes hunk order.
- Commentary HTML is inserted only in allowed placeholder regions.
- Source code HTML is escaped.

## Smoke Tests

Fixture report:

```bash
uv run pytest
uv run git-diff-report render \
  --repo tests/fixtures/repo_a \
  --since "2000-01-01" \
  --output /tmp/report.html \
  --commentary-template \
  --llm-packet /tmp/report.llm.json
```

AI3D-style local smoke:

```bash
uv run git-diff-report render \
  --config examples/ai3d-lanefinder.toml \
  --since "2026-05-11 00:00" \
  --author "Simon Sefcik" \
  --include-nonmatching-authors \
  --output /tmp/ai3d-report.html \
  --commentary-template \
  --llm-packet /tmp/ai3d-report.llm.json
```

Expected:

- Simon Orchestrator commit included if present.
- Miroslav Step 3 commits included as context only when requested.
- T3 checkpoint commits ignored.
- Step 4 tag conflict reported if still present.
- HTML opens offline.
- Diff snippets are ordered by deterministic score before LLM order is applied.

## Implementation Steps

1. Create `~/dev/git-diff-report`.
2. Add `pyproject.toml`.
3. Implement model dataclasses.
4. Implement config loading.
5. Implement Git subprocess helpers.
6. Implement commit/file/snippet extraction.
7. Implement deterministic commit/snippet scoring.
8. Implement HTML renderer with Pygments.
9. Implement LLM packet writer.
10. Implement order/commentary JSON validator.
11. Implement `--apply-order`.
12. Add tests.
13. Add AI3D example config.
14. Add Codex skill files.
15. Run tests.
16. Run fixture smoke.
17. Run AI3D smoke to `/tmp`.
18. Review generated HTML.

## Public Interfaces

Stable v1 command:

```bash
git-diff-report render
```

Stable v1 generated files:

```text
report.html
report.llm.json
report.order.json
```

Stable v1 HTML markers:

```html
<section id="overall-commentary">
<section class="commit-section" data-commit="...">
<section class="snippet" data-snippet="...">
<table class="sdiff">
<col class="lncol">
<col class="codecol">
```

## Assumptions and Defaults

- Repo path: `~/dev/git-diff-report`.
- Language: Python.
- CLI dependency manager: `uv`.
- Output: single self-contained HTML.
- LLM role: Codex skill ranks commits and snippets, writes commentary.
- CLI role: deterministic Git facts, snippets, HTML, and safe application of LLM ordering.
- Printing Press: not used in v1.
- Default Git scope: remote refs only.
- Default fetch: enabled.
- Default tag fetch: enabled, warnings only.
- Default ignored subject: `t3 checkpoint`.
- Default hunk context: 4 lines.
- Default line-number width: 42px.
- Default large-file threshold: 5000 rendered lines per file.

## Done Criteria

- `git-diff-report render` generates a useful report for one or more local Git repos.
- HTML is self-contained, syntax-highlighted, and readable.
- Commit ordering can be overridden by LLM output.
- Diff snippet ordering can be overridden by LLM output.
- Commentary is inserted safely by commit/snippet ID.
- Fetch warnings are visible.
- Tests pass.
- Codex skill provides a repeatable workflow from “make this report” to final HTML.
