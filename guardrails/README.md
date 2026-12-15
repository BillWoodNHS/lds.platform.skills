# Guardrails

Hooks and settings that consuming repos commit, so the safe state does not depend on anyone remembering it. The settings template that wires these up, and `setup-lds-repo` that installs them, follow in later v0.1.0 tasks.

## Hooks

| Hook | Blocks |
| --- | --- |
| [`hooks/dbt_guard.py`](hooks/dbt_guard.py) | dbt commands that would connect to anything but an allow-listed **local DuckDB** target (read from `profiles.yml`, so a Snowflake target called `dev` is still blocked); the Snowflake CLIs `snow` and `snowsql`; `python -c` that imports the Snowflake connector or Snowpark |
| [`hooks/git_guard.py`](hooks/git_guard.py) | Force-push in any form, deleting remote branches, pushing to `main` or `master` (including a plain `git push` from them), `reset --hard`, `clean -f`, `branch -D`/`-M`, `checkout .`, `checkout -f` and `restore .` |

Both hooks share [`hooks/shell_parse.py`](hooks/shell_parse.py), which turns a Bash command into the simple commands it would run (following `&&`, `bash -c`, `eval`, `$(...)` and backticks, and ignoring here-document bodies). Copy it with them.

Hooks are standard-library Python 3 (CI tests 3.12 and 3.13), so they run on Windows laptops and Linux CI alike. Each reads Claude Code's `PreToolUse` JSON on stdin and exits with code 2 and a reason to block. Its tests are in `tests/`, and CI runs them on Ubuntu and Windows.

## dbt target allow-list

`dbt_guard.py` reads `.claude/lds-guardrails.json` in the project:

```json
{"dbt": {"allowed_targets": ["dev"]}}
```

Without the file the allow-list is `["dev"]`. A target is allowed only if it is on the list **and** `profiles.yml` shows `type: duckdb`; the file cannot allow Snowflake. When the hook cannot tell which target or type a command would use (a Jinja default target, a YAML alias, no `profiles.yml`), it blocks and asks for an explicit `--target`.

## What hooks are, and are not

Hooks stop an agent's **mistakes**. They are not a security boundary against a determined adversary: a hook inspects the command text, and a sufficiently indirect command (a script file written and then run, for example) can get past it. The hard boundaries are elsewhere: branch protection on the server, credentials an agent never has, and the Claude Code sandbox. The PRD (section 5.2) sets out how those layers fit together.

When a hook cannot tell whether a command is safe (it cannot parse it, or cannot tell which branch a plain `git push` would push), it blocks. That is the safe default.
