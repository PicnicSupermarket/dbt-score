"""dbt utilities."""

import contextlib
import os
from collections.abc import Callable, Iterable, Iterator
from functools import wraps
from pathlib import Path
from typing import Any, cast

# Conditionally import dbt objects.
try:
    DBT_INSTALLED = True
    from dbt.cli.main import (  # type: ignore[import-not-found, unused-ignore]
        dbtRunner,
        dbtRunnerResult,
    )
except ImportError:
    DBT_INSTALLED = False


class DbtNotInstalledException(Exception):
    """Raised when trying to run dbt when dbt is not installed."""


class DbtParseException(Exception):
    """Raised when dbt parse fails."""

    def __init__(self, root_cause: BaseException | None = None):
        """Initialize the exception."""
        super().__init__()
        self.root_cause = root_cause

    def __str__(self) -> str:
        """Return a string representation of the exception."""
        if self.root_cause:
            return f"dbt parse failed.\n\n{self.root_cause!s}"

        return (
            "dbt parse failed. Root cause not found. Please run `dbt parse` manually."
        )


class DbtLsException(Exception):
    """Raised when dbt ls fails."""


def dbt_required(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator for methods that require dbt to be installed."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not DBT_INSTALLED:
            raise DbtNotInstalledException(
                "This option requires dbt to be installed in the same Python"
                "environment as dbt-score."
            )
        return func(*args, **kwargs)

    return wrapper


@contextlib.contextmanager
def _disable_dbt_stdout() -> Iterator[None]:
    with contextlib.redirect_stdout(None):
        yield


def _project_dir_args(project_dir: Path | None) -> list[str]:
    """Get the dbt arguments selecting the project directory."""
    return ["--project-dir", str(project_dir)] if project_dir else []


@dbt_required
def dbt_parse(project_dir: Path | None = None) -> "dbtRunnerResult":
    """Parse a dbt project.

    Args:
        project_dir: The dbt project directory. dbt's own default is used if None.

    Returns:
        The dbt parse run result.

    Raises:
        DbtParseException: dbt parse failed.
    """
    cmd = ["parse", *_project_dir_args(project_dir)]
    with _disable_dbt_stdout():
        result: dbtRunnerResult = dbtRunner().invoke(cmd)

    if not result.success:
        raise DbtParseException(root_cause=result.exception)

    return result


@dbt_required
def dbt_ls(
    select: Iterable[str] | None,
    exclude: Iterable[str] | None = None,
    project_dir: Path | None = None,
) -> Iterable[str]:
    """Run dbt ls."""
    cmd = [
        "ls",
        "--resource-types",
        "model",
        "source",
        "snapshot",
        "exposure",
        "seed",
        "--output",
        "name",
        *_project_dir_args(project_dir),
    ]
    if select:
        cmd += ["--select", *select]
    if exclude:
        cmd += ["--exclude", *exclude]

    with _disable_dbt_stdout():
        result: dbtRunnerResult = dbtRunner().invoke(cmd)

    if not result.success:
        raise DbtLsException("dbt ls failed.") from result.exception

    selected = cast(Iterable[str], result.result)  # mypy hint
    return selected


def get_default_manifest_path(project_dir: Path | None = None) -> Path:
    """Get the manifest path.

    Args:
        project_dir: The dbt project directory. Takes precedence over the
            `DBT_PROJECT_DIR` environment variable.
    """
    return (
        Path().cwd()
        / (project_dir or Path(os.getenv("DBT_PROJECT_DIR", "")))
        / os.getenv("DBT_TARGET_DIR", "target")
        / "manifest.json"
    )
