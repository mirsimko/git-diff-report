import subprocess
from pathlib import Path

from git_diff_report.git_ops import collect_repo_commits
from git_diff_report.model import RepoSpec


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _commit(repo: Path, filename: str, text: str, message: str, author: str = "Alice <alice@example.test>") -> str:
    (repo / filename).parent.mkdir(parents=True, exist_ok=True)
    (repo / filename).write_text(text, encoding="utf-8")
    _git(repo, "add", filename)
    _git(repo, "-c", f"user.name={author.split(' <')[0]}", "-c", f"user.email={author.split('<')[1].rstrip('>')}", "commit", "-m", message)
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


def test_collects_commits_since_and_ignores_subject(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _commit(repo, "a.py", "print(1)\n", "Initial")
    _commit(repo, "b.py", "print(2)\n", "t3 checkpoint local")
    _commit(repo, "c.py", "print(3)\n", "Feature")

    result = collect_repo_commits(
        RepoSpec("Repo", repo),
        since="2000-01-01",
        until=None,
        remotes_only=False,
        author_filters=(),
        include_nonmatching_authors=False,
        ignore_subject_regex=("t3 checkpoint",),
        include_file_regex=(),
        exclude_file_regex=(),
        context_lines=4,
        max_rendered_lines_per_file=5000,
    )

    assert [commit.subject for commit in result.included_commits] == ["Feature", "Initial"]
    assert result.excluded_summary == ("Repo: ignored subject t3 checkpoint local",)


def test_author_context_commits_are_separated(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _commit(repo, "a.py", "print(1)\n", "Alice change", "Alice <alice@example.test>")
    _commit(repo, "b.py", "print(2)\n", "Bob change", "Bob <bob@example.test>")

    result = collect_repo_commits(
        RepoSpec("Repo", repo),
        since="2000-01-01",
        until=None,
        remotes_only=False,
        author_filters=("Alice",),
        include_nonmatching_authors=True,
        ignore_subject_regex=(),
        include_file_regex=(),
        exclude_file_regex=(),
        context_lines=4,
        max_rendered_lines_per_file=5000,
    )

    assert [commit.subject for commit in result.included_commits] == ["Alice change"]
    assert [commit.subject for commit in result.context_commits] == ["Bob change"]


def test_stat_preserves_git_leading_padding(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _commit(repo, "initial.txt", "init\n", "Initial")
    _commit(repo, "components/s3_build_geometry.yml", "geometry\n", "Add geometry")
    _commit(repo, "pipelines/main.yaml", "main\n", "Add pipeline")

    result = collect_repo_commits(
        RepoSpec("Repo", repo),
        since="2000-01-01",
        until=None,
        remotes_only=False,
        author_filters=(),
        include_nonmatching_authors=False,
        ignore_subject_regex=(),
        include_file_regex=(),
        exclude_file_regex=(),
        context_lines=4,
        max_rendered_lines_per_file=5000,
    )

    stats = {commit.subject: commit.stat for commit in result.included_commits}
    stat_lines = stats["Add pipeline"].splitlines()

    assert stat_lines[0].startswith(" ")
    assert stat_lines[0] == " pipelines/main.yaml | 1 +"
    assert stat_lines[1] == " 1 file changed, 1 insertion(+)"
