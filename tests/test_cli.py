"""Test the CLI."""

import sys
from unittest.mock import MagicMock, patch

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


def test_list_and_lint_project_dir(tmp_path, monkeypatch, manifest_path):
    """Test that manifest, config and custom rules come from the project dir."""
    project_dir = tmp_path / "project"
    (project_dir / "target").mkdir(parents=True)
    (project_dir / "target" / "manifest.json").write_text(
        manifest_path.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (project_dir / "pyproject.toml").write_text(
        '[tool.dbt-score]\nrule_namespaces = ["project_dir_rules"]\n', encoding="utf-8"
    )
    (project_dir / "project_dir_rules.py").write_text(
        "from dbt_score import Model, RuleViolation, rule\n\n\n"
        "@rule\n"
        "def always_fails(model: Model) -> RuleViolation:\n"
        '    """Always fail."""\n'
        '    return RuleViolation("From the project dir.")\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DBT_TARGET_DIR", raising=False)
    monkeypatch.setattr(sys, "path", sys.path.copy())

    listed = CliRunner().invoke(
        list_command,
        [
            "--project-dir",
            "project",
            "--selected-rule",
            "project_dir_rules.always_fails",
        ],
        catch_exceptions=False,
    )
    assert listed.exit_code == 0
    assert "project_dir_rules.always_fails" in listed.output
    assert str(project_dir) not in sys.path

    result = CliRunner().invoke(
        lint, ["--project-dir", "project"], catch_exceptions=False
    )

    assert result.exit_code == 1
    assert "From the project dir." in result.output


def test_lint_project_dir_run_dbt_parse(tmp_path, monkeypatch):
    """Test that the project dir is passed on to dbt parse and the linting."""
    monkeypatch.delenv("DBT_TARGET_DIR", raising=False)
    with (
        patch("dbt_score.cli.dbt_parse") as mock_dbt_parse,
        patch("dbt_score.cli.lint_dbt_project") as mock_lint,
    ):
        CliRunner().invoke(lint, ["--project-dir", str(tmp_path), "-p"])

    project_dir = tmp_path.resolve()
    mock_dbt_parse.assert_called_once_with(project_dir)
    assert mock_lint.call_args.kwargs["project_dir"] == project_dir
    assert (
        mock_lint.call_args.kwargs["manifest_path"]
        == project_dir / "target" / "manifest.json"
    )


def test_lint_project_dir_with_manifest(tmp_path, manifest_path):
    """Test that an explicit manifest takes precedence over the project dir."""
    with patch("dbt_score.cli.lint_dbt_project") as mock_lint:
        CliRunner().invoke(
            lint, ["--project-dir", str(tmp_path), "--manifest", str(manifest_path)]
        )

    assert mock_lint.call_args.kwargs["manifest_path"] == manifest_path


def test_lint_non_existing_project_dir(tmp_path):
    """Test lint with a project dir that doesn't exist."""
    result = CliRunner().invoke(lint, ["--project-dir", str(tmp_path / "nope")])

    assert result.exit_code == 2
    assert "does not exist" in result.output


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
