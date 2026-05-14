from pathlib import Path

from git_diff_report.config import load_config, merge_options


def test_config_loads_and_resolves_relative_repo_paths(tmp_path: Path) -> None:
    config_path = tmp_path / "report.toml"
    root = tmp_path / "repos"
    config_path.write_text(
        f"""
title = "Test Report"
repo_root = "{root}"
default_since = "2026-05-11 00:00"
remotes_only = false
fetch = false
fetch_tags = false
context_lines = 8
max_rendered_lines_per_file = 123
ignore_subject_regex = ["checkpoint"]

[[repos]]
name = "Repo A"
path = "repo-a"
""",
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.title == "Test Report"
    assert config.default_since == "2026-05-11 00:00"
    assert config.repos[0].name == "Repo A"
    assert config.repos[0].path == root / "repo-a"
    assert config.remotes_only is False
    assert config.fetch is False
    assert config.fetch_tags is False
    assert config.context_lines == 8
    assert config.max_rendered_lines_per_file == 123
    assert config.ignore_subject_regex == ("checkpoint",)


def test_cli_options_override_config(tmp_path: Path) -> None:
    config_path = tmp_path / "report.toml"
    config_path.write_text(
        """
title = "Config Title"
default_since = "monday 00:00"

[[repos]]
name = "Config Repo"
path = "/tmp/config-repo"
""",
        encoding="utf-8",
    )
    config = load_config(config_path)

    options = merge_options(
        config,
        repo_paths=(tmp_path / "adhoc",),
        repo_root=tmp_path,
        since="2026-05-14",
        title="CLI Title",
        remotes_only=False,
        fetch=False,
        fetch_tags=False,
        context_lines=2,
        max_rendered_lines_per_file=50,
        ignore_subject_regex=("skip me",),
    )

    assert options.title == "CLI Title"
    assert options.since == "2026-05-14"
    assert options.repos[0].name == "adhoc"
    assert options.repos[0].path == tmp_path / "adhoc"
    assert options.remotes_only is False
    assert options.fetch is False
    assert options.fetch_tags is False
    assert options.context_lines == 2
    assert options.max_rendered_lines_per_file == 50
    assert options.ignore_subject_regex == ("skip me",)
