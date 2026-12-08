"""Unit tests for the rule registry."""

import os
import sys

import pytest

from dbt_score import Severity
from dbt_score.config import Config
from dbt_score.exceptions import DuplicatedRuleException
from dbt_score.rule_registry import RuleRegistry


def test_rule_registry_discovery(default_config):
    """Ensure rules can be found in a given namespace recursively."""
    r = RuleRegistry(default_config)
    r._load("tests.rules")
    assert sorted(r._rules.keys()) == [
        "tests.rules.nested.example.rule_test_nested_example",
        "tests.rules.rules.rule_test_example",
    ]
    assert list(r._rule_filters.keys()) == [
        "tests.rules.rule_filters.skip_model1",
        "tests.rules.rule_filters.skip_schemaX",
    ]


def test_disabled_rule_registry_discovery():
    """Ensure disabled rules are not discovered."""
    config = Config()
    config.disabled_rules = ["tests.rules.nested.example.rule_test_nested_example"]
    r = RuleRegistry(config)
    r._load("tests.rules")
    assert sorted(r._rules.keys()) == [
        "tests.rules.rules.rule_test_example",
    ]


def test_configured_rule_registry_discovery(valid_config_path):
    """Ensure rules are discovered and configured correctly."""
    config = Config()
    config._load_toml_file(str(valid_config_path))
    r = RuleRegistry(config)
    r._load("tests.rules")
    assert r.rules["tests.rules.rules.rule_test_example"].severity == Severity.CRITICAL


def test_rule_registry_no_duplicates(default_config):
    """Ensure no duplicate rule names can coexist."""
    r = RuleRegistry(default_config)
    r._load("tests.rules")
    with pytest.raises(DuplicatedRuleException):
        r._load("tests.rules")


def test_rule_registry_core_rules(default_config):
    """Ensure core rules are automatically discovered."""
    r = RuleRegistry(default_config)
    r.load_all()
    assert len(r.rules) > 0


def test_rule_registry_rule_filters(valid_config_path, model1, model2):
    """Test config filters are loaded."""
    config = Config()
    config._load_toml_file(str(valid_config_path))
    r = RuleRegistry(config)
    r._load("tests.rules")
    r._load_filters_into_rules()

    assert not r.rules["tests.rules.rules.rule_test_example"].should_evaluate(model1)
    assert r.rules["tests.rules.rules.rule_test_example"].should_evaluate(model2)


def test_rule_registry_project_dir_ignores_cwd(tmp_path, monkeypatch, default_config):
    """Test that rules from cwd are not loaded when linting another project dir."""
    cwd, project_dir = tmp_path / "cwd", tmp_path / "project"
    for directory, modules in (
        (cwd, ("shared", "cwd_only")),
        (project_dir, ("shared",)),
    ):
        (directory / "both_dirs_rules").mkdir(parents=True)
        for module in modules:
            (directory / "both_dirs_rules" / f"{module}.py").write_text(
                "from dbt_score import Model, rule\n\n\n"
                "@rule\n"
                f"def from_{directory.name}(model: Model) -> None:\n"
                '    """A rule."""\n',
                encoding="utf-8",
            )
    monkeypatch.chdir(cwd)
    # As set up by `python -m`
    monkeypatch.setattr(sys, "path", [os.getcwd(), *sys.path])
    expected_path = [*sys.path, str(project_dir)]
    default_config.overload({"rule_namespaces": ["both_dirs_rules"]})

    registry = RuleRegistry(default_config)
    registry.load_all(project_dir)

    assert list(registry.rules) == ["both_dirs_rules.shared.from_project"]
    assert sys.path == expected_path
