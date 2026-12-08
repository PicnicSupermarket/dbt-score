# Get started

`dbt-score` is a Python library that is easy to install and use. The minimum
required version of Python is `3.11`.

## Installation

Installation of `dbt-score` is simple:

```shell
pip install dbt-score
```

In order to run `dbt-score` with all its features, be sure to install
`dbt-score` in the same environment as `dbt-core`.

## Usage

`dbt-score` uses the output of `dbt parse` (`manifest.json`) as input.
Therefore, it is recommended to run `dbt-score` from the root of your dbt
project. By default, it will look for `manifest.json` in dbt's `target`
directory.

`dbt-score` can be executed from the command line:

```shell
dbt-score lint
```

To use a different manifest file, use the `--manifest` option:

```shell
dbt-score lint --manifest path/to/manifest.json
```

It's also possible to automatically run `dbt parse`, to generate the
`manifest.json` file:

```shell
dbt-score lint --run-dbt-parse
```

To lint a dbt project located in another directory, use the `--project-dir`
option:

```shell
dbt-score lint --project-dir path/to/project --run-dbt-parse
```

The manifest and the `pyproject.toml` configuration are then looked up in that
directory, and it is passed on to dbt. Custom rules are loaded from it as well
as from the current working directory, the project's taking precedence. A path
given with `--manifest` is still relative to the current working directory.

As with dbt, `profiles.yml` is not looked up in the project directory: if yours
is there, set `DBT_PROFILES_DIR`.

To lint only a selection of dbt entities, the argument `--select` can be used.
It accepts any
[dbt node selection syntax](https://docs.getdbt.com/reference/node-selection/syntax):

```shell
dbt-score lint --select +my_model+
```

To exclude specific dbt entities from linting, the argument `--exclude` can be
used. It also accepts any
[dbt node exclusion syntax](https://docs.getdbt.com/reference/node-selection/exclude):

```shell
dbt-score lint --exclude my_model+
```

Both `--select` and `--exclude` can be combined:

```shell
dbt-score lint --select +my_model+ --exclude my_model+
```

To get more information on how to run `dbt-score`, `--help` can be used:

```shell
dbt-score --help
```

```shell
dbt-score lint --help
```
