"""Unit tests for the rule registry."""

import os
import sys

import pytest

from dbt_score import Severity
from dbt_score.config import Config
from dbt_score.exceptions import DuplicatedRuleException, RuleNotFoundException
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


def test_selected_rule_registry_discovery():
    """Ensure only selected rules are discovered."""
    config = Config()
    config.selected_rules = ["tests.rules.nested.example.rule_test_nested_example"]
    r = RuleRegistry(config)
    r._load("tests.rules")
    assert sorted(r._rules.keys()) == [
        "tests.rules.nested.example.rule_test_nested_example",
    ]


def test_selected_rule_ignores_disabled_rules():
    """Ensure selected rules are discovered even if they are disabled."""
    config = Config()
    config.disabled_rules = ["tests.rules.nested.example.rule_test_nested_example"]
    config.selected_rules = ["tests.rules.nested.example.rule_test_nested_example"]
    r = RuleRegistry(config)
    r._load("tests.rules")
    assert sorted(r._rules.keys()) == [
        "tests.rules.nested.example.rule_test_nested_example",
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


@pytest.mark.parametrize(
    "namespace,cwd_first,inject_cwd,expected",
    [
        # Console script: cwd is not in the Python path yet
        ("script_rules", False, True, ["cwd_only.from_cwd", "shared.from_project"]),
        # `python -m` puts cwd first
        ("module_rules", True, True, ["cwd_only.from_cwd", "shared.from_project"]),
        ("no_cwd_rules", False, False, ["shared.from_project"]),
    ],
)
def test_rule_registry_project_dir(
    tmp_path,
    monkeypatch,
    default_config,
    namespace,
    cwd_first,
    inject_cwd,
    expected,
):
    """Test that rules of the project dir are loaded and take precedence over cwd."""
    cwd, project_dir = tmp_path / "cwd", tmp_path / "project"
    for directory, modules in (
        (cwd, ("shared", "cwd_only")),
        (project_dir, ("shared",)),
    ):
        (directory / namespace).mkdir(parents=True)
        for module in modules:
            (directory / namespace / f"{module}.py").write_text(
                "from dbt_score import Model, rule\n\n\n"
                "@rule\n"
                f"def from_{directory.name}(model: Model) -> None:\n"
                '    """A rule."""\n',
                encoding="utf-8",
            )
    monkeypatch.chdir(cwd)
    cwd_entries = [os.getcwd()] if cwd_first else []
    monkeypatch.setattr(sys, "path", [*cwd_entries, *sys.path])
    default_config.overload(
        {"rule_namespaces": [namespace], "inject_cwd_in_python_path": inject_cwd}
    )

    registry = RuleRegistry(default_config)
    before = sys.path.copy()
    registry.load_all(project_dir)
    assert sys.path == before

    assert sorted(registry.rules) == [f"{namespace}.{name}" for name in expected]


def test_selected_rule_not_found():
    """Ensure an error is raised when a selected rule does not exist."""
    config = Config()
    config.rule_namespaces = ["tests.rules"]
    config.selected_rules = ["tests.rules.does_not_exist"]
    r = RuleRegistry(config)
    with pytest.raises(RuleNotFoundException):
        r.load_all()


def test_disabled_rule_not_found():
    """Ensure an error is raised when a disabled rule does not exist."""
    config = Config()
    config.rule_namespaces = ["tests.rules"]
    config.disabled_rules = ["tests.rules.does_not_exist"]
    r = RuleRegistry(config)
    with pytest.raises(RuleNotFoundException):
        r.load_all()


def test_explicit_project_dir_with_cwd_injection_disabled(
    tmp_path, monkeypatch, default_config
):
    """An explicit --project-dir . still supplies the project's rules."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "path", [p for p in sys.path if p not in ("", os.getcwd())]
    )
    (tmp_path / "explicit_rules.py").write_text(
        "from dbt_score import Model, rule\n\n\n"
        "@rule\n"
        "def example(model: Model) -> None:\n"
        '    """A rule."""\n',
        encoding="utf-8",
    )
    default_config.overload(
        {"rule_namespaces": ["explicit_rules"], "inject_cwd_in_python_path": False}
    )
    registry = RuleRegistry(default_config)
    registry.load_all(tmp_path.resolve())
    assert list(registry.rules) == ["explicit_rules.example"]
