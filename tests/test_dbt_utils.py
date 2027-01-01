"""Test the dbt utilities."""

from pathlib import Path
from unittest.mock import patch

from dbt_score.dbt_utils import dbt_ls, dbt_parse, get_default_manifest_path


def test_default_manifest_path_project_dir(monkeypatch):
    """Test that the project dir takes precedence over `DBT_PROJECT_DIR`."""
    monkeypatch.setenv("DBT_PROJECT_DIR", "from_env")
    monkeypatch.delenv("DBT_TARGET_DIR", raising=False)

    assert get_default_manifest_path() == Path.cwd() / "from_env/target/manifest.json"
    assert get_default_manifest_path(Path("/some/project")) == Path(
        "/some/project/target/manifest.json"
    )


def test_dbt_commands_project_dir():
    """Test that the project dir is passed on to dbt."""
    with patch("dbt_score.dbt_utils.dbtRunner") as mock_runner:
        invoke = mock_runner.return_value.invoke
        dbt_parse(Path("/some/project"))
        invoke.assert_called_with(["parse", "--project-dir", "/some/project"])

        dbt_parse()
        invoke.assert_called_with(["parse"])

        dbt_ls(["+model"], project_dir=Path("/some/project"))
        cmd = invoke.call_args.args[0]
        assert cmd[cmd.index("--project-dir") + 1] == "/some/project"
