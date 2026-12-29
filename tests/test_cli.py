"""Test the CLI."""

from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from dbt_score.cli import lint, list_command
from dbt_score.dbt_utils import DbtParseException
from dbt_score.scoring import Score


def test_invalid_options():
    """Test invalid cli options."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint, ["--manifest", "fake_manifest.json", "--run-dbt-parse"]
        )
        assert result.exit_code == 2  # pylint: disable=PLR2004


def test_selected_and_disabled_rule_cannot_be_combined():
    """Test that --selected-rule and --disabled-rule cannot be used together."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        for command, args in [
            (lint, ["--manifest", "fake_manifest.json"]),
            (list_command, []),
        ]:
            result = runner.invoke(
                command,
                [*args, "--selected-rule", "foo", "--disabled-rule", "bar"],
            )
            assert result.exit_code == 2  # pylint: disable=PLR2004
            assert "cannot be used with" in result.output


def test_lint_selected_rule(manifest_path):
    """Test that lint only runs the selected rule."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint,
            [
                "--manifest",
                manifest_path,
                "--show",
                "all",
                "--selected-rule",
                "dbt_score.rules.generic.has_owner",
            ],
        )
        assert "dbt_score.rules.generic.has_owner" in result.output
        assert "dbt_score.rules.generic.has_description" not in result.output


def test_list_selected_rule():
    """Test that list only shows the selected rule."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            list_command, ["--selected-rule", "dbt_score.rules.generic.has_owner"]
        )
        assert result.exit_code == 0
        assert "dbt_score.rules.generic.has_owner" in result.output
        assert "dbt_score.rules.generic.has_description" not in result.output


def test_lint_existing_manifest(manifest_path):
    """Test lint with an existing manifest."""
    runner = CliRunner()
    # We want to actually test linting the manifest
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(lint, ["--manifest", manifest_path, "--show", "all"])
        assert result.exit_code == 1  # Expected to fail due to rules in test data


@pytest.mark.parametrize(
    ("config_show", "cli_args", "expected_show"),
    [
        (None, [], "failing-rules"),
        ("all", [], "all"),
        ("failing-items", [], "failing-items"),
        ("all", ["--show", "failing-items"], "failing-items"),
        ("all", ["--show", "failing-rules"], "failing-rules"),
    ],
)
def test_lint_show_from_config(
    config_show, cli_args, expected_show, manifest_path, tmp_path, monkeypatch
):
    """Test that `show` is read from the config, and that --show overrides it."""
    show_option = f'show = "{config_show}"' if config_show else ""
    (tmp_path / "pyproject.toml").write_text(
        f"[tool.dbt-score]\n{show_option}\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    with patch("dbt_score.cli.lint_dbt_project") as mock_lint:
        CliRunner().invoke(lint, ["--manifest", manifest_path, *cli_args])

    assert mock_lint.call_args.kwargs["config"].show == expected_show


def test_lint_non_existing_manifest(caplog):
    """Test lint with a non-existing manifest."""
    runner = CliRunner()

    # Provide manifest in command line
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint, ["--manifest", "fake_manifest.json"], catch_exceptions=False
        )
        assert result.exit_code == 2
        assert "dbt's manifest.json could not be found" in caplog.text

    # Use default manifest path
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(lint, catch_exceptions=False)

        assert result.exit_code == 2
        assert "dbt's manifest.json could not be found" in caplog.text


def test_lint_unparseable_manifest(tmp_path, caplog):
    """Test lint with a manifest that is not valid JSON."""
    runner = CliRunner()
    invalid_manifest = tmp_path / "manifest.json"
    invalid_manifest.write_text("", encoding="utf-8")

    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint, ["--manifest", invalid_manifest], catch_exceptions=False
        )

    assert result.exit_code == 2
    assert "dbt's manifest.json could not be parsed" in caplog.text


def test_lint_dbt_parse_exception(caplog):
    """Test lint with a dbt parse error."""
    runner = CliRunner()

    with patch("dbt_score.cli.dbt_parse") as mock_dbt_parse:
        mock_dbt_parse.side_effect = DbtParseException()
        result = runner.invoke(lint, ["-p"], catch_exceptions=False)
    assert result.exit_code == 2
    assert "dbt parse failed." in caplog.text


def test_lint_dbt_not_installed(caplog, manifest_path):
    """Test lint with a valid manifest when dbt is not installed."""
    runner = CliRunner()

    with patch("dbt_score.dbt_utils.DBT_INSTALLED", new=False):
        result = runner.invoke(lint, ["-m", manifest_path], catch_exceptions=False)

    # Since our seeds have failing rules that make the exit code 1,
    # we'll accept that as correct behavior
    assert result.exit_code == 1


def test_lint_dbt_not_installed_v(caplog):
    """Test lint with dbt parse when dbt is not installed."""
    runner = CliRunner()

    with patch("dbt_score.dbt_utils.DBT_INSTALLED", new=False):
        result = runner.invoke(lint, ["-p"])
    assert result.exit_code == 2
    assert "DbtNotInstalledException" in caplog.text


def test_lint_other_exception(manifest_path, caplog):
    """Test lint with an unexpected error."""
    runner = CliRunner()

    with patch("dbt_score.cli.lint_dbt_project") as mock_lint_dbt_project:
        mock_lint_dbt_project.side_effect = Exception("some error")
        result = runner.invoke(
            lint, ["--manifest", manifest_path], catch_exceptions=False
        )
    assert result.exit_code == 2
    assert caplog.text.startswith("ERROR")


def test_fail_project_under(manifest_path):
    """Test `fail_project_under`."""
    # Create a mock evaluation with a low project score
    mock_eval = MagicMock()
    mock_eval.project_score = Score(5.0, "🥉")  # Score below 10.0
    mock_eval.scores.values.return_value = []

    with patch("dbt_score.cli.lint_dbt_project") as mock_lint:
        mock_lint.return_value = mock_eval
        runner = CliRunner()
        result = runner.invoke(
            lint, ["--manifest", manifest_path, "--fail-project-under", "10.0"]
        )

        # Since we're mocking the evaluation, we should get exit code 1
        assert result.exit_code == 1


def test_fail_any_item_under(manifest_path):
    """Test `fail_any_item_under`."""
    # Create a mock evaluation with a low model score
    mock_eval = MagicMock()
    mock_eval.project_score = Score(8.0, "🥈")
    # Create a mock scores dict with a low value
    mock_scores = {MagicMock(): Score(4.0, "🥉")}  # Score below 10.0
    mock_eval.scores = mock_scores

    with patch("dbt_score.cli.lint_dbt_project") as mock_lint:
        mock_lint.return_value = mock_eval
        runner = CliRunner()
        result = runner.invoke(
            lint, ["--manifest", manifest_path, "--fail-any-item-under", "10.0"]
        )

        # Since we're mocking the evaluation with a low score, we should get exit code 1
        assert result.exit_code == 1


def test_lint_fail_thresholds_zero(manifest_path):
    """A threshold of 0 is honored (not treated as unset)."""
    mock_eval = MagicMock()
    mock_eval.project_score = Score(0.0, "🚧")
    mock_eval.scores = {MagicMock(): Score(0.0, "🚧")}

    with (
        patch("dbt_score.cli.lint_dbt_project") as mock_lint,
        patch("dbt_score.cli.Config._load_toml_file"),
    ):
        mock_lint.return_value = mock_eval
        runner = CliRunner()
        result = runner.invoke(
            lint,
            [
                "--manifest",
                manifest_path,
                "--fail-project-under",
                "0",
                "--fail-any-item-under",
                "0",
            ],
        )
    # With thresholds at 0 and scores at 0, nothing is strictly under -> pass.
    assert result.exit_code == 0


def test_lint_selected_rule_not_found(manifest_path, caplog):
    """Test that lint fails when a selected rule does not exist."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint, ["--manifest", manifest_path, "--selected-rule", "does.not.exist"]
        )
        assert result.exit_code == 2  # pylint: disable=PLR2004
        assert "does.not.exist" in caplog.text


def test_list_selected_rule_not_found():
    """Test that list fails when a selected rule does not exist."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(list_command, ["--selected-rule", "does.not.exist"])
        assert result.exit_code == 2  # pylint: disable=PLR2004
        assert "does.not.exist" in result.output


def test_lint_disabled_rule_not_found(manifest_path, caplog):
    """Test that lint fails when a disabled rule does not exist."""
    runner = CliRunner()
    with patch("dbt_score.cli.Config._load_toml_file"):
        result = runner.invoke(
            lint, ["--manifest", manifest_path, "--disabled-rule", "does.not.exist"]
        )
        assert result.exit_code == 2  # pylint: disable=PLR2004
        assert "does.not.exist" in caplog.text
