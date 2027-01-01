"""Unit tests for the linting functionality."""

from unittest.mock import patch

from dbt_score.config import Config
from dbt_score.lint import lint_dbt_project


@patch("dbt_score.lint.Evaluation")
def test_lint_dbt_project(mock_evaluation, manifest_path):
    """Test linting the dbt project."""
    # Instance of classes are the same Mocks
    mock_evaluation.return_value = mock_evaluation

    lint_dbt_project(manifest_path=manifest_path, config=Config(), format="plain")

    mock_evaluation.evaluate.assert_called_once()


def test_lint_dbt_project_dir_selection(manifest_path, tmp_path, default_config):
    """Test that the project dir is passed on to dbt ls."""
    with (
        patch("dbt_score.models.dbt_ls", return_value=["model1"]) as mock_dbt_ls,
        patch("dbt_score.lint.RuleRegistry"),
        patch("dbt_score.lint.Evaluation"),
    ):
        lint_dbt_project(
            manifest_path=manifest_path,
            config=default_config,
            format="plain",
            select=["+model1"],
            project_dir=tmp_path,
        )

    mock_dbt_ls.assert_called_once_with(["+model1"], None, tmp_path)
