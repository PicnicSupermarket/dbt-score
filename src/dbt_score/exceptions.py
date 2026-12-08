"""dbt-score exceptions."""


class DuplicatedRuleException(Exception):
    """Two rules with the same name are defined."""

    def __init__(self, rule_name: str):
        """Instantiate exception."""
        super().__init__(
            f"Rule {rule_name} is defined twice. Rules must have unique names."
        )


class RuleNotFoundException(Exception):
    """Selected or disabled rules could not be found."""

    def __init__(self, rule_names: list[str]):
        """Instantiate exception."""
        super().__init__(f"Rule(s) not found: {', '.join(rule_names)}.")
