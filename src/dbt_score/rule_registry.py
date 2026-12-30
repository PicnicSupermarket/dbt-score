"""Rule registry.

This module implements rule discovery.
"""

import importlib
import logging
import os
import pkgutil
import sys
from collections.abc import Iterator
from pathlib import Path

from dbt_score.config import Config
from dbt_score.exceptions import DuplicatedRuleException, RuleNotFoundException
from dbt_score.rule import Rule, RuleConfig
from dbt_score.rule_filter import RuleFilter

logger = logging.getLogger(__name__)


class RuleRegistry:
    """A container for configured rules."""

    def __init__(self, config: Config) -> None:
        """Instantiate a rule registry."""
        self.config = config
        self._rules: dict[str, Rule] = {}
        self._rule_filters: dict[str, RuleFilter] = {}
        self._discovered_rule_names: set[str] = set()

    @property
    def rules(self) -> dict[str, Rule]:
        """Get all rules."""
        return self._rules

    @property
    def rule_filters(self) -> dict[str, RuleFilter]:
        """Get all filters."""
        return self._rule_filters

    def _walk_packages(self, namespace_name: str) -> Iterator[str]:
        """Walk packages and sub-packages recursively."""
        try:
            namespace = importlib.import_module(namespace_name)
        except ImportError:  # no custom rule in Python path
            if namespace_name != "dbt_score_rules":
                logger.warning(f"Can't import {namespace_name}.")
            return

        if not hasattr(namespace, "__path__"):
            # When called with a leaf, i.e. a module, don't attempt to iterate
            yield namespace_name
            return

        for package in pkgutil.walk_packages(
            namespace.__path__, namespace.__name__ + "."
        ):
            yield package.name

    def _load(self, namespace_name: str) -> None:
        """Load rules and filters found in a given namespace."""
        for module_name in self._walk_packages(namespace_name):
            module = importlib.import_module(module_name)
            for obj_name in dir(module):
                obj = module.__dict__[obj_name]
                # Skip adding objects imported from other modules
                if type(obj) is type and module.__name__ != obj.__module__:
                    continue
                if type(obj) is type and issubclass(obj, Rule) and obj is not Rule:
                    self._add_rule(obj)
                if (
                    type(obj) is type
                    and issubclass(obj, RuleFilter)
                    and obj is not RuleFilter
                ):
                    self._add_filter(obj)

    def _add_rule(self, rule: type[Rule]) -> None:
        """Initialize and add a rule."""
        rule_name = rule.source()
        if rule_name in self._rules:
            raise DuplicatedRuleException(rule_name)
        self._discovered_rule_names.add(rule_name)
        if self.config.selected_rules:
            should_load = rule_name in self.config.selected_rules
        else:
            should_load = rule_name not in self.config.disabled_rules
        if should_load:
            rule_config = self.config.rules_config.get(rule_name, RuleConfig())
            self._rules[rule_name] = rule(rule_config=rule_config)

    def _add_filter(self, rule_filter: type[RuleFilter]) -> None:
        """Initialize and add a filter."""
        filter_name = rule_filter.source()
        if filter_name in self._rule_filters:
            raise DuplicatedRuleException(filter_name)
        self._rule_filters[filter_name] = rule_filter()

    def load_all(self, project_dir: Path | None = None) -> None:
        """Load all rules, core and third-party.

        Args:
            project_dir: A dbt project directory to also load rules from, taking
                precedence over the current working directory.
        """
        original_path = sys.path.copy()
        try:
            cwd = os.getcwd()
            if self.config.inject_cwd_in_python_path and cwd not in sys.path:
                sys.path.append(cwd)
            if project_dir and str(project_dir) != cwd:
                # Put the project ahead of cwd even when launched with python -m.
                if str(project_dir) in sys.path:
                    sys.path.remove(str(project_dir))
                position = next(
                    (i for i, path in enumerate(sys.path) if path in ("", cwd)),
                    len(sys.path),
                )
                sys.path.insert(position, str(project_dir))

            for namespace in self.config.rule_namespaces:
                self._load(namespace)
        finally:
            sys.path[:] = original_path

        self._load_filters_into_rules()
        # Report names passed to --selected-rule or --disabled-rule that match
        # no rule, so a typo gives an error instead of being silently ignored.
        # Disabled rules are never loaded, so check against every rule found.
        unknown_rules = [
            name
            for name in [*self.config.selected_rules, *self.config.disabled_rules]
            if name not in self._discovered_rule_names
        ]
        if unknown_rules:
            raise RuleNotFoundException(unknown_rules)

    def _load_filters_into_rules(self) -> None:
        """Loads RuleFilters into Rule objects.

        If the config of the rule has filter names in the `rule_filter_names` key,
        load those filters from the rule registry into the actual `rule_filters` field.
        Configuration overwrites any pre-existing filters.
        """
        for rule in self._rules.values():
            filter_names: list[str] = rule.rule_filter_names or []
            if len(filter_names) > 0:
                rule.set_filters(
                    rule_filter
                    for name, rule_filter in self.rule_filters.items()
                    if name in filter_names
                )
