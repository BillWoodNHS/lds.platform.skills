# Guardrails

Hooks and settings that consuming repos commit, so the safe state does not depend on anyone remembering it. The settings template that wires these up, and `setup-lds-repo` that installs them, follow in later v0.1.0 tasks.

## Hooks

| Hook | Blocks |
| --- | --- |
| [`hooks/git_guard.py`](hooks/git_guard.py) | Force-push in any form, deleting remote branches, pushing to `main` or `master` (including a plain `git push` from them), `reset --hard`, `clean -f`, `branch -D`/`-M`, `checkout .`, `checkout -f` and `restore .` |

Hooks are standard-library Python 3 (CI tests 3.12 and 3.13), so they run on Windows laptops and Linux CI alike. Each reads Claude Code's `PreToolUse` JSON on stdin and exits with code 2 and a reason to block. Its tests are in `tests/`, and CI runs them on Ubuntu and Windows.

## What hooks are, and are not

Hooks stop an agent's **mistakes**. They are not a security boundary against a determined adversary: a hook inspects the command text, and a sufficiently indirect command (a script file written and then run, for example) can get past it. The hard boundaries are elsewhere: branch protection on the server, credentials an agent never has, and the Claude Code sandbox. The PRD (section 5.2) sets out how those layers fit together.

When a hook cannot tell whether a command is safe (it cannot parse it, or cannot tell which branch a plain `git push` would push), it blocks. That is the safe default.
