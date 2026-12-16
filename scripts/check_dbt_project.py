"""Check a dbt project against the rules in standards/dbt.md that a script can check.

- engine-neutral-models: a model does not branch on the target engine (`target.type`,
  `target.name`, `adapter.type()`) unless it carries a valid `lds-exception` comment.
- no-database-names: model configs, in model files and in the `models:`, `seeds:` and
  `snapshots:` blocks of YAML files, do not set `database` or `snowflake_warehouse` to a
  string literal, or to anything that branches on the target.
- env-example: the project has an `env.example` next to `dbt_project.yml`, holding names and
  comments only, and listing every `env_var('NAME')` the project uses.

These are line and pattern checks, not a dbt or YAML parser, so they can be fooled on purpose.
They are meant to catch the usual mistakes; review catches the rest.

An exception to engine-neutral-models is one comment in the model file, in SQL or Jinja form:

    -- lds-exception: engine-neutral-models #123 Snowflake-only function until the macro lands
    {# lds-exception: engine-neutral-models BillWoodNHS/lds.datapoints#45 reason #}

The rule ID, an issue reference (`#123` or `owner/repo#123`) and a reason are all required.

Standard-library Python only, so it runs in CI and on Windows laptops alike. Copy it into a
consuming repo as it is; it reads nothing from this repo.
Usage: python check_dbt_project.py [path ...]
Each path is a dbt project or a folder holding dbt projects (found by `dbt_project.yml`);
the default is the current folder. Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ENV_EXAMPLE = "env.example"
SKIP_DIRS = {"target", "dbt_packages", "dbt_modules", "logs", "node_modules", "venv"}
SCANNED = {".sql", ".yml", ".yaml"}

# Branching on the engine or environment the model runs against.
ENGINE_BRANCH = re.compile(
    r"\btarget\s*\.\s*(?:type|name)\b"
    r"|\btarget\s*\[\s*['\"](?:type|name)['\"]\s*\]"
    r"|\badapter\s*\.\s*type\s*\(")
# Rules that allow an exception, and the exception comment's exact form.
EXCEPTION_RULES = {"engine-neutral-models"}
EXCEPTION_MENTION = re.compile(r"lds-exception", re.IGNORECASE)
EXCEPTION = re.compile(
    r"(?:--|\{#-?)\s*lds-exception:[ \t]+(?P<rule>[a-z0-9-]+)[ \t]+"
    r"(?P<issue>(?:[\w.-]+/[\w.-]+)?#[1-9][0-9]*)[ \t]+(?P<reason>.*?)\s*(?:-?#\})?\s*$")
CONFIG_KEYS = {"database", "snowflake_warehouse"}
CONFIG_CALL = re.compile(r"\bconfig\s*\(")
YAML_BLOCKS = {"models", "seeds", "snapshots"}
YAML_KEY = re.compile(r"^\s*(?:-\s+)?\+?(database|snowflake_warehouse)\s*:\s*(.*?)\s*$")
TOP_LEVEL_KEY = re.compile(r"^([A-Za-z0-9_-]+)\s*:")
QUOTED = re.compile(r"""^(['"]).*\1$""", re.DOTALL)
ENV_VAR = re.compile(r"""\benv_var\s*\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]""")
ENV_NAME = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=?$")
MODEL_PATHS = re.compile(r"^model-paths\s*:\s*\[([^\]]*)\]", re.MULTILINE)


def without_comments(sql: str) -> str:
    """Drop Jinja `{# #}` and SQL `--` comments, so text in them is not read as code."""
    sql = re.sub(r"\{#.*?#\}", "", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", "", sql)


def check_exceptions(rel: str, text: str) -> tuple[list[str], set[str]]:
    """Return problems with a file's `lds-exception` comments, and the rules they except."""
    errors, excepted = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not EXCEPTION_MENTION.search(line):
            continue
        match = EXCEPTION.search(line)
        if not match or not match.group("reason"):
            errors.append(f"{rel}:{number}: malformed lds-exception; write "
                          "'-- lds-exception: <rule-id> #<issue> <reason>'")
        elif match.group("rule") not in EXCEPTION_RULES:
            errors.append(f"{rel}:{number}: rule '{match.group('rule')}' allows no lds-exception")
        else:
            excepted.add(match.group("rule"))
    return errors, excepted


def config_args(sql: str) -> list[tuple[str, str]]:
    """Return (key, value) for each top-level `key=value` argument of every `config(...)` call."""
    args = []
    for call in CONFIG_CALL.finditer(sql):
        depth, quote, start, parts = 1, None, call.end(), []
        i = start
        while i < len(sql) and depth:
            char = sql[i]
            if quote:
                quote = None if char == quote else quote
            elif char in "'\"":
                quote = char
            elif char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
            elif char == "," and depth == 1:
                parts.append(sql[start:i])
                start = i + 1
            i += 1
        parts.append(sql[start:i - 1] if not depth else sql[start:i])
        for part in parts:
            key, sep, value = part.partition("=")
            if sep and not value.startswith("="):
                args.append((key.strip(), value.strip()))
    return args


def names_a_database(value: str) -> bool:
    """True if a config value is a string literal or branches on the target."""
    return bool(QUOTED.match(value) or ENGINE_BRANCH.search(value))


def check_model_sql(rel: str, text: str) -> list[str]:
    errors, excepted = check_exceptions(rel, text)
    code = without_comments(text)
    branches = ENGINE_BRANCH.search(code)
    if branches and "engine-neutral-models" not in excepted:
        errors.append(f"{rel}: engine-specific SQL ('{branches.group(0)}') belongs in a macro "
                      "(engine-neutral-models), or the model needs an lds-exception comment")
    if not branches and "engine-neutral-models" in excepted:
        errors.append(f"{rel}: lds-exception for engine-neutral-models, but the model has no "
                      "engine-specific SQL; remove the comment")
    for key, value in config_args(code):
        if key in CONFIG_KEYS and names_a_database(value):
            errors.append(f"{rel}: config {key}={value} names a database or warehouse; use a "
                          "var (no-database-names)")
    return errors


def check_yaml(rel: str, text: str) -> list[str]:
    """`database` and `snowflake_warehouse` under the top-level models, seeds and snapshots
    blocks are Jinja that neither is a bare literal nor branches on the target."""
    errors, block = [], None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith((" ", "\t", "-")):
            top = TOP_LEVEL_KEY.match(line)
            block = top.group(1) if top else None
            continue
        match = YAML_KEY.match(line)
        if block not in YAML_BLOCKS or not match:
            continue
        key, value = match.group(1), re.sub(r"\s+#.*$", "", match.group(2))
        if not value:
            continue
        inner = value[1:-1] if QUOTED.match(value) else value
        jinja = re.fullmatch(r"\{\{(.*)\}\}", inner.strip(), re.DOTALL)
        if not jinja or names_a_database(jinja.group(1).strip()):
            errors.append(f"{rel}:{number}: {key}: {value} names a database or warehouse; use "
                          "\"{{ var('...') }}\" (no-database-names)")
    return errors


def check_env_example(project: Path, rel_project: str, used: dict[str, str]) -> list[str]:
    rel = f"{rel_project}/{ENV_EXAMPLE}" if rel_project != "." else ENV_EXAMPLE
    try:
        text = (project / ENV_EXAMPLE).read_text(encoding="utf-8")
    except OSError:
        return [f"{rel}: missing; list the project's environment variables in it, names only "
                "(env-example)"]
    errors, listed = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = ENV_NAME.match(stripped)
        if match:
            listed.add(match.group(1))
        else:
            errors.append(f"{rel}:{number}: write 'NAME=' with no value, or a '#' comment; "
                          "env.example never holds values (env-example)")
    for name in sorted(set(used) - listed):
        errors.append(f"{rel}: does not list {name}, used in {used[name]} (env-example)")
    return errors


def model_paths(project_yml: str) -> list[str]:
    match = MODEL_PATHS.search(project_yml)
    if not match:
        return ["models"]
    return [p.strip().strip("'\"") for p in match.group(1).split(",") if p.strip()]


def project_files(project: Path):
    """Every file in the project worth reading, skipping build output, packages and hidden folders."""
    for folder, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(files):
            path = Path(folder) / name
            if path.suffix in SCANNED:
                yield path


def check_project(project: Path, root: Path) -> list[str]:
    def rel(path: Path) -> str:
        return path.relative_to(root).as_posix() if path != root else "."

    project_yml = (project / "dbt_project.yml").read_text(encoding="utf-8")
    models = [(project / p).resolve() for p in model_paths(project_yml)]
    errors, used = [], {}
    for path in project_files(project):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            errors.append(f"{rel(path)}: cannot read: {exc}")
            continue
        for name in ENV_VAR.findall(text):
            used.setdefault(name, rel(path))
        in_models = any(path.resolve().is_relative_to(m) for m in models)
        if path.suffix == ".sql" and in_models:
            errors.extend(check_model_sql(rel(path), text))
        elif path.suffix in {".yml", ".yaml"} and (in_models or path.name == "dbt_project.yml"):
            errors.extend(check_yaml(rel(path), text))
    return errors + check_env_example(project, rel(project), used)


def find_projects(path: Path) -> list[Path]:
    """The dbt project at `path`, or else every one below it."""
    if (path / "dbt_project.yml").is_file():
        return [path]
    projects = []
    for folder, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        if "dbt_project.yml" in files:
            projects.append(Path(folder))
    return projects


def check(paths: list[Path]) -> list[str]:
    errors = []
    for path in paths:
        root = path.resolve()
        projects = find_projects(root)
        if not projects:
            errors.append(f"{path}: no dbt_project.yml found")
        for project in projects:
            errors.extend(check_project(project, root))
    return errors


def main(argv: list[str]) -> int:
    errors = check([Path(p) for p in argv[1:]] or [Path(".")])
    for error in errors:
        print(f"ERROR {error}")
    print("All dbt project checks passed." if not errors else f"{len(errors)} problem(s) found.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
