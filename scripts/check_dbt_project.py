"""Check a dbt project against the rules in standards/dbt.md that a script can check.

- engine-neutral-models: a model does not branch on the target engine (`target.type`,
  `target.name`, `adapter.type()`) in its Jinja unless it carries a valid `lds-exception`
  comment. Jinja inside SQL `--` comments counts, because dbt still renders it.
- no-database-names: `config()` calls in model and snapshot files, and the `models:`, `seeds:`
  and `snapshots:` blocks of dbt_project.yml and of YAML files under the model, seed and
  snapshot paths, do not set `database`, `target_database` or `snowflake_warehouse` to a
  string literal, or to anything that branches on the target.
- env-example: the project has an `env.example` next to `dbt_project.yml`, holding names and
  comments only, and listing every `env_var('NAME')` the project uses.

These are line and pattern checks, not a dbt or YAML parser, so they can be fooled on purpose.
They are meant to catch the usual mistakes; review catches the rest.

An exception to engine-neutral-models is one comment in the model file, in SQL or Jinja form,
opening on the same line as `lds-exception:`:

    -- lds-exception: engine-neutral-models #123 Snowflake-only function until the macro lands
    {# lds-exception: engine-neutral-models BillWoodNHS/lds.datapoints#45 reason #}

The rule ID, an issue reference (`#123` or `owner/repo#123`) and a reason are all required.

Standard-library Python only, so it runs in CI and on Windows laptops alike. Copy it into a
consuming repo as it is; it reads nothing from this repo.
Usage: python check_dbt_project.py [--exclude GLOB ...] [path ...]
Each path is a dbt project or a folder holding dbt projects (found by `dbt_project.yml`;
a nested project, such as `integration_tests/`, is checked as a project of its own);
the default is the current folder. `--exclude GLOB` (repeatable) skips every project whose
folder, relative to the path given, matches the glob, for example
`--exclude 'tests/fixtures/*'` for synthetic test fixture projects. `*` matches across
folders. An excluded project is not checked, and its files are not checked as part of the
project around it. Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import re
from fnmatch import fnmatchcase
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
CONFIG_KEYS = {"database", "target_database", "snowflake_warehouse"}
CONFIG_CALL = re.compile(r"\bconfig\s*\(")
YAML_BLOCKS = {"models", "seeds", "snapshots"}
YAML_KEY = re.compile(
    r"^\s*(?:-\s+)?\+?(database|target_database|snowflake_warehouse)\s*:\s*(.*?)\s*$")
TOP_LEVEL_KEY = re.compile(r"^([A-Za-z0-9_-]+)\s*:")
QUOTED = re.compile(r"""^(['"]).*\1$""", re.DOTALL)
ENV_VAR = re.compile(r"""\benv_var\s*\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]""")
ENV_NAME = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=?$")
JINJA_BLOCK = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)


def without_comments(sql: str) -> str:
    """Drop Jinja `{# #}` comments, so text in them is not read as code. SQL `--` comments
    stay: dbt still renders the Jinja in them."""
    return re.sub(r"\{#.*?#\}", "", sql, flags=re.DOTALL)


def engine_branch(code: str):
    """The first engine branch inside a Jinja `{{ }}` or `{% %}` block. Plain SQL is not
    searched, so a table aliased `target` (`target.name`) is not read as branching."""
    for block in JINJA_BLOCK.finditer(code):
        match = ENGINE_BRANCH.search(block.group(0))
        if match:
            return match
    return None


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
                if char == "\\":
                    i += 1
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


def check_config_sql(rel: str, code: str) -> list[str]:
    errors = []
    for key, value in config_args(code):
        if key in CONFIG_KEYS and names_a_database(value):
            errors.append(f"{rel}: config {key}={value} names a database or warehouse; use a "
                          "var (no-database-names)")
    return errors


def check_model_sql(rel: str, text: str) -> list[str]:
    errors, excepted = check_exceptions(rel, text)
    code = without_comments(text)
    branches = engine_branch(code)
    if branches and "engine-neutral-models" not in excepted:
        errors.append(f"{rel}: engine-specific SQL ('{branches.group(0)}') belongs in a macro "
                      "(engine-neutral-models), or the model needs an lds-exception comment")
    if not branches and "engine-neutral-models" in excepted:
        errors.append(f"{rel}: lds-exception for engine-neutral-models, but the model has no "
                      "engine-specific SQL; remove the comment")
    return errors + check_config_sql(rel, code)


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
        text = (project / ENV_EXAMPLE).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return [f"{rel}: missing; list the project's environment variables in it, names only "
                "(env-example)"]
    except (OSError, ValueError) as exc:
        return [f"{rel}: cannot read: {exc}"]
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


def project_paths(project_yml: str, key: str) -> list[str]:
    """The folders a `*-paths` key of dbt_project.yml lists, in flow (`[a, b]`) or block
    (`- a`) form, or dbt's default folder when the key is absent."""
    lines = project_yml.splitlines()
    for number, line in enumerate(lines):
        match = re.match(r"""^['"]?%s['"]?\s*:\s*(.*?)\s*(?:#.*)?$""" % re.escape(key), line)
        if not match:
            continue
        value = match.group(1)
        if value.startswith("["):
            items = value.strip("[]").split(",")
        else:
            items = []
            for item in lines[number + 1:]:
                entry = re.match(r"^\s*-\s*(.*?)\s*(?:#.*)?$", item)
                if entry:
                    items.append(entry.group(1))
                elif item.strip() and not item.lstrip().startswith("#"):
                    break
        return [p.strip().strip("'\"") for p in items if p.strip()]
    return [key.split("-")[0] + "s"]


def project_files(project: Path):
    """Every file in the project worth reading, skipping build output, packages, hidden
    folders and nested dbt projects (such as `integration_tests/`), which are checked apart."""
    for folder, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not (Path(folder) / d / "dbt_project.yml").is_file())
        for name in sorted(files):
            path = Path(folder) / name
            if path.suffix in SCANNED:
                yield path


def check_project(project: Path, root: Path) -> list[str]:
    def rel(path: Path) -> str:
        return path.relative_to(root).as_posix() if path != root else "."

    try:
        project_yml = (project / "dbt_project.yml").read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as exc:
        return [f"{rel(project / 'dbt_project.yml')}: cannot read: {exc}"]
    paths = {key: [(project / p).resolve() for p in project_paths(project_yml, key)]
             for key in ("model-paths", "seed-paths", "snapshot-paths")}
    errors, used = [], {}
    for folder in paths["model-paths"]:
        if not folder.is_dir():
            errors.append(f"{rel(project)}: model path {folder.name} does not exist, so no "
                          "model was checked")
    for path in project_files(project):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, ValueError) as exc:
            errors.append(f"{rel(path)}: cannot read: {exc}")
            continue
        for name in ENV_VAR.findall(text):
            used.setdefault(name, rel(path))
        under = {key: any(path.resolve().is_relative_to(f) for f in folders)
                 for key, folders in paths.items()}
        if path.suffix == ".sql" and under["model-paths"]:
            errors.extend(check_model_sql(rel(path), text))
        elif path.suffix == ".sql" and under["snapshot-paths"]:
            errors.extend(check_config_sql(rel(path), without_comments(text)))
        elif path.suffix in {".yml", ".yaml"} and (any(under.values())
                                                   or path.name == "dbt_project.yml"):
            errors.extend(check_yaml(rel(path), text))
    return errors + check_env_example(project, rel(project), used)


def find_projects(path: Path) -> list[Path]:
    """The dbt project at `path`, if any, and every one below it."""
    projects = []
    for folder, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        if "dbt_project.yml" in files:
            projects.append(Path(folder))
    return projects


def excluded(project: Path, root: Path, excludes: list[str]) -> bool:
    """True when the project's folder, relative to `root`, matches one of the globs."""
    rel = project.relative_to(root).as_posix() if project != root else "."
    return any(fnmatchcase(rel, glob.strip("/") or ".") for glob in excludes)


def check(paths: list[Path], excludes: list[str] | None = None) -> list[str]:
    errors = []
    for path in paths:
        root = path.resolve()
        projects = find_projects(root)
        if not projects:
            errors.append(f"{path}: no dbt_project.yml found")
        for project in projects:
            if not excluded(project, root, excludes or []):
                errors.extend(check_project(project, root))
    return errors


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="check_dbt_project.py",
        description="Check dbt projects against the scriptable rules in standards/dbt.md "
                    "(engine-neutral-models, no-database-names, env-example).")
    parser.add_argument("paths", nargs="*", metavar="path",
                        help="a dbt project, or a folder holding dbt projects "
                             "(default: the current folder)")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                        help="skip projects whose folder, relative to the path given, "
                             "matches GLOB (for example 'tests/fixtures/*'); repeatable")
    args = parser.parse_args(argv[1:])
    errors = check([Path(p) for p in args.paths] or [Path(".")], args.exclude)
    for error in errors:
        print(f"ERROR {error}")
    print("All dbt project checks passed." if not errors else f"{len(errors)} problem(s) found.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
