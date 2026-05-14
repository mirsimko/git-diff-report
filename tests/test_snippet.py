from git_diff_report.model import DiffRow
from git_diff_report.snippet import build_snippets, score_snippet


PATCH = """@@ -1,5 +1,6 @@
 keep
-old_env: py311
+new_env: py312
 same
@@ -20,3 +21,4 @@
 def run():
-    return 1
+    return 2
+# comment
"""


def test_hunk_snippets_get_stable_ids_and_headers() -> None:
    snippets = build_snippets(
        commit_sha="abcdef123456",
        file_id="src_app_py",
        file_path="src/app.py",
        patch=PATCH,
        context_lines=4,
    )

    assert [snippet.id for snippet in snippets] == [
        "snippet:abcdef123456:src_app_py:0",
        "snippet:abcdef123456:src_app_py:1",
    ]
    assert snippets[0].hunk_header == "@@ -1,5 +1,6 @@"
    assert snippets[1].old_start == 20
    assert snippets[1].new_start == 21
    assert all(isinstance(row, DiffRow) for row in snippets[0].old_rows)


def test_score_snippet_prioritizes_runtime_config_over_docs() -> None:
    env_snippet = build_snippets(
        commit_sha="abc",
        file_id="env",
        file_path="environments/prod.yml",
        patch=PATCH,
        context_lines=4,
    )[0]
    docs_snippet = build_snippets(
        commit_sha="abc",
        file_id="docs",
        file_path="docs/plan.md",
        patch=PATCH,
        context_lines=4,
    )[0]

    assert score_snippet(env_snippet).deterministic_score > score_snippet(docs_snippet).deterministic_score
    assert "environment" in score_snippet(env_snippet).deterministic_reason
