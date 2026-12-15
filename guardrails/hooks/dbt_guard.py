"""Claude Code PreToolUse hook (Bash and PowerShell tools): keep agents away from Snowflake.

Blocks, in any Bash command an agent runs:
  - dbt commands that would connect to a database, unless the target is on
    the repo's allow-list AND profiles.yml shows it is local DuckDB.
    Target names are not trusted: a target called `dev` that points at
    Snowflake is blocked.
  - Snowflake command-line tools (`snow`, `snowsql`).
  - Python one-liners (`python -c`) that import the Snowflake connector or
    Snowpark.

dbt commands that never connect (deps, clean, parse, ls/list, init,
docs serve, --version, --help) are allowed whatever the target.

The allow-list lives in `.claude/lds-guardrails.json` in the project:
    {"dbt": {"allowed_targets": ["dev"]}}
Without that file the allow-list is ["dev"]. Only targets of type `duckdb`
can ever be allowed: the file cannot add Snowflake.

When the hook cannot tell which target or type a command would use (no
dbt_project.yml, no profiles.yml, a target set by a Jinja expression, a YAML
alias), it blocks and asks for an explicit `--target`. That is the safe
default.

Reads the hook JSON on stdin; exits 2 with a reason on stderr to block.
Standard-library Python 3 only (with shell_parse.py beside it).
"""

from __future__ import annotations

import json
import os
import sys
from typing import Mapping, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_parse import iter_commands, option_value  # noqa: E402

ALLOWED_TYPES = {"duckdb"}
DEFAULT_ALLOWED_TARGETS = ["dev"]
CONFIG_FILE = os.path.join(".claude", "lds-guardrails.json")
DBT_NAMES = {"dbt", "dbt.exe"}
SNOWFLAKE_CLIS = {"snow", "snow.exe", "snowsql", "snowsql.exe"}
PYTHONS = {"python", "python3", "python.exe", "python3.exe", "py", "py.exe"}
RUNNERS = {"uv", "uvx", "poetry", "pipenv", "pdm", "hatch", "pixi", "pipx", "conda", "mamba"}
SNOWFLAKE_MODULES = ("snowflake.connector", "snowflake.snowpark", "import snowflake", "from snowflake")
DBT_SUBCOMMANDS = {
    "build", "run", "test", "seed", "snapshot", "compile", "show", "run-operation", "source",
    "debug", "docs", "retry", "clone", "deps", "clean", "parse", "ls", "list", "init", "help",
}
NO_CONNECTION = {"deps", "clean", "parse", "ls", "list", "init", "help"}


class Unknown(Exception):
    """The hook cannot tell what a dbt command would connect to."""


def read_simple_yaml(text: str) -> dict:
    """Read the nested `key: value` mappings of a dbt YAML file.

    Enough for dbt_project.yml's `profile` and profiles.yml's targets and
    types; lists are skipped. An alias (`*name`) is kept as text, so a
    target defined by alias has no readable type and is blocked.
    """
    root: dict = {}
    stack = [(-1, root)]
    for raw in text.replace("\r\n", "\n").split("\n"):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("- ") or stripped == "-":
            continue
        if "#" in stripped and "'" not in stripped and '"' not in stripped:
            stripped = stripped.split(" #", 1)[0].rstrip()
        key, sep, value = stripped.partition(":")
        if not sep:
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        key, value = key.strip().strip("'\""), value.strip()
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if value == "" or (value.startswith("&") and " " not in value):
            child: dict = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            if value.startswith("&"):
                value = value.split(" ", 1)[1].strip()
            parent[key] = value.strip("'\"")
    return root


def read_yaml_file(path: str) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as handle:
            return read_simple_yaml(handle.read())
    except OSError:
        return None


def allowed_targets(project_root: str) -> list[str]:
    path = os.path.join(project_root, CONFIG_FILE)
    if not os.path.exists(path):
        return list(DEFAULT_ALLOWED_TARGETS)
    try:
        with open(path, encoding="utf-8") as handle:
            targets = json.load(handle)["dbt"]["allowed_targets"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Unknown(f"{CONFIG_FILE} could not be read ({exc})") from exc
    if not isinstance(targets, list) or not all(isinstance(t, str) for t in targets):
        raise Unknown(f"{CONFIG_FILE}: dbt.allowed_targets must be a list of target names")
    return targets


def resolve_target(args: list[str], cwd: str, environ: Mapping[str, str]) -> tuple[str, str]:
    """Return (target name, connection type) that a dbt command would use."""
    project_dir = option_value(args, "--project-dir") or environ.get("DBT_PROJECT_DIR") or "."
    project_dir = os.path.join(cwd, os.path.expanduser(project_dir))
    project = read_yaml_file(os.path.join(project_dir, "dbt_project.yml"))
    if not project or not isinstance(project.get("profile"), str):
        raise Unknown("no dbt_project.yml with a `profile` was found")
    profile_name = project["profile"]

    home = environ.get("HOME") or environ.get("USERPROFILE") or os.path.expanduser("~")
    explicit = option_value(args, "--profiles-dir") or environ.get("DBT_PROFILES_DIR")
    candidates = ([os.path.join(cwd, os.path.expanduser(explicit))] if explicit
                  else [cwd, os.path.join(home, ".dbt")])
    profiles = None
    for directory in candidates:
        profiles = read_yaml_file(os.path.join(directory, "profiles.yml"))
        if profiles is not None:
            break
    if profiles is None:
        raise Unknown("no profiles.yml was found")
    profile = profiles.get(profile_name)
    if not isinstance(profile, dict):
        raise Unknown(f"profile '{profile_name}' was not found in profiles.yml")

    target = option_value(args, "--target", "-t") or environ.get("DBT_TARGET") or profile.get("target")
    if not isinstance(target, str) or not target or "{{" in target:
        raise Unknown("the default target is not a plain name")
    outputs = profile.get("outputs")
    output = outputs.get(target) if isinstance(outputs, dict) else None
    if not isinstance(output, dict):
        raise Unknown(f"target '{target}' has no readable settings in profiles.yml")
    kind = output.get("type")
    if not isinstance(kind, str) or "{{" in kind:
        raise Unknown(f"target '{target}' has no plain `type`")
    return target, kind


def dbt_args(argv: list[str]) -> Optional[list[str]]:
    """The arguments after `dbt`, if this simple command runs dbt."""
    head = os.path.basename(argv[0]).lower()
    if head in DBT_NAMES:
        return argv[1:]
    if head in PYTHONS and "-m" in argv:
        j = argv.index("-m")
        if j + 1 < len(argv) and argv[j + 1].split(".")[0] == "dbt":
            return argv[j + 2:]
    if head in RUNNERS:
        for j, word in enumerate(argv[1:], start=1):
            if os.path.basename(word).lower() in DBT_NAMES:
                return argv[j + 1:]
    return None


def check_dbt(args: list[str], cwd: str, environ: Mapping[str, str], project_root: str) -> Optional[str]:
    words = [a for a in args if not a.startswith("-")]
    sub = next((w for w in words if w in DBT_SUBCOMMANDS), None)
    if sub is None or sub in NO_CONNECTION:
        return None
    if sub == "docs" and "serve" in words:
        return None
    try:
        allowed = allowed_targets(project_root)
        target, kind = resolve_target(args, cwd, environ)
    except Unknown as exc:
        return f"cannot tell which database this dbt command would use: {exc}. Pass --target with a local DuckDB target"
    if kind not in ALLOWED_TYPES:
        return f"dbt target '{target}' is type '{kind}'; agents may only run dbt against local DuckDB"
    if target not in allowed:
        return f"dbt target '{target}' is not on this repo's allow-list ({', '.join(allowed) or 'empty'})"
    return None


def check_command(command: str, cwd: str = ".", environ: Optional[Mapping[str, str]] = None,
                  project_root: Optional[str] = None) -> Optional[str]:
    """Return why the command is blocked, or None to allow it."""
    environ = dict(os.environ if environ is None else environ)
    cwd = os.path.abspath(cwd)
    project_root = project_root or environ.get("CLAUDE_PROJECT_DIR") or cwd
    try:
        commands = list(iter_commands(command))
    except ValueError:
        lowered = command.lower()
        if "dbt" in lowered or "snow" in lowered:
            return "the command could not be parsed safely"
        return None
    for inline_env, argv in commands:
        head = os.path.basename(argv[0]).lower()
        if head in {"cd", "pushd"} and len(argv) > 1:
            # Follow `cd dir && dbt ...` so the right project is checked.
            cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(argv[1])))
            continue
        if head in SNOWFLAKE_CLIS:
            return f"`{argv[0]}` connects to Snowflake; agents have no Snowflake access"
        if head in PYTHONS and "-c" in argv:
            script = argv[argv.index("-c") + 1] if argv.index("-c") + 1 < len(argv) else ""
            if any(module in script for module in SNOWFLAKE_MODULES):
                return "Python that imports the Snowflake connector is not allowed; agents have no Snowflake access"
        args = dbt_args(argv)
        if args is not None:
            reason = check_dbt(args, cwd, {**environ, **inline_env}, project_root)
            if reason:
                return reason
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        print("dbt_guard: could not read the hook input; blocking to be safe.", file=sys.stderr)
        return 2
    if payload.get("tool_name", "Bash") not in ("Bash", "PowerShell"):
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    cwd = payload.get("cwd") or os.getcwd()
    reason = check_command(command, cwd=cwd)
    if reason:
        print(f"Blocked by LDS dbt guardrail: {reason}. Command: {command}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
