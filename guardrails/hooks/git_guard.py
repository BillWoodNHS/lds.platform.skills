"""Claude Code PreToolUse hook (Bash and PowerShell tools): block destructive git commands.

Blocks, in any Bash command an agent runs:
  - force-pushing in any form (--force, -f, --force-with-lease, +refspec, --mirror)
    and deleting remote branches (--delete, -d, :branch)
  - pushing to a protected branch (main, master), including a plain `git push`
    while the current branch is protected, and `git push --all`
  - git reset --hard
  - git clean -f (unless it is a dry run, -n)
  - git branch -D / -M, or --delete with --force
  - git checkout . / git checkout -f, and git restore of the whole working tree

Normal pushes to feature branches are allowed. The command is tokenised, not
matched as text, so `git -C dir push`, extra spaces, chained commands,
`bash -c "..."` and git aliases are all seen. When the command cannot be
parsed and mentions git, it is blocked: the safe default.

Reads the hook JSON on stdin; exits 2 with a reason on stderr to block.
Standard-library Python 3 only (with shell_parse.py beside it), so it runs on Windows and Linux (CI tests 3.12 and 3.13).

Adapted from the idea in mattpocock/skills, skills/misc/git-guardrails-claude-code
(MIT, Copyright (c) 2026 Matt Pocock; see LICENSE.mattpocock-skills). Rewritten.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_parse import iter_commands, long_flags, positionals, short_flags, tokenise  # noqa: E402

PROTECTED_BRANCHES = {"main", "master"}
# git options that take a separate value.
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}
WHOLE_TREE = {".", ":/", ":/.", "*", "./"}

BranchLookup = Callable[[Optional[str]], Optional[str]]
AliasLookup = Callable[[str, Optional[str]], Optional[str]]


def current_branch(git_dir: Optional[str]) -> Optional[str]:
    """The checked-out branch in git_dir (or the working directory), or None."""
    try:
        out = subprocess.run(
            ["git", *(["-C", git_dir] if git_dir else []), "symbolic-ref", "--quiet", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def git_alias(name: str, git_dir: Optional[str]) -> Optional[str]:
    """The expansion of a git alias, or None."""
    try:
        out = subprocess.run(
            ["git", *(["-C", git_dir] if git_dir else []), "config", "--get", f"alias.{name}"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def is_git(word: str) -> bool:
    return os.path.basename(word).lower() in {"git", "git.exe"}


def check_push(args: list[str], git_dir: Optional[str], branch_of: BranchLookup) -> Optional[str]:
    shorts, longs = short_flags(args), long_flags(args)
    if "f" in shorts or longs & {"--force", "--force-with-lease", "--force-if-includes"}:
        return "force-push is not allowed"
    if "--mirror" in longs:
        return "git push --mirror is not allowed"
    if "d" in shorts or "--delete" in longs:
        return "deleting a remote branch is not allowed"
    if "--all" in longs or "--branches" in longs:
        return "git push --all would push protected branches"
    pos = positionals(args, {"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
    refspecs = pos[1:]
    if not refspecs:
        branch = branch_of(git_dir)
        if branch is None:
            return "cannot tell which branch a plain `git push` would push; name the branch"
        if branch in PROTECTED_BRANCHES:
            return f"pushing to {branch} is not allowed; push a feature branch and open a pull request"
        return None
    for spec in refspecs:
        if spec.startswith("+"):
            return "force-push (+refspec) is not allowed"
        src, colon, dst = spec.partition(":")
        if colon and not src:
            return "deleting a remote branch is not allowed"
        target = dst if colon else src
        if target in {"HEAD", "@"}:
            target = branch_of(git_dir) or ""
            if not target:
                return "cannot tell which branch HEAD is; name the branch"
        name = target.removeprefix("refs/heads/")
        if name in PROTECTED_BRANCHES:
            return f"pushing to {name} is not allowed; push a feature branch and open a pull request"
    return None


def check_git(argv: list[str], branch_of: BranchLookup, alias_of: AliasLookup, depth: int) -> Optional[str]:
    """argv starts after the `git` word."""
    git_dir, i = None, 0
    while i < len(argv) and argv[i].startswith("-"):
        opt = argv[i]
        if opt == "-c" and i + 1 < len(argv) and argv[i + 1].lower().startswith("alias."):
            return "defining a git alias inline (-c alias.…) is not allowed"
        if opt == "-C" and i + 1 < len(argv):
            git_dir = argv[i + 1] if git_dir is None else os.path.join(git_dir, argv[i + 1])
        i += 2 if opt in GIT_OPTS_WITH_VALUE else 1
    if i >= len(argv):
        return None
    sub, args = argv[i], argv[i + 1:]

    if sub == "push":
        return check_push(args, git_dir, branch_of)
    if sub == "reset":
        return "git reset --hard is not allowed" if "--hard" in long_flags(args) else None
    if sub == "clean":
        shorts, longs = short_flags(args), long_flags(args)
        dry_run = "n" in shorts or "--dry-run" in longs
        if ("f" in shorts or "--force" in longs) and not dry_run:
            return "git clean -f is not allowed"
        return None
    if sub == "branch":
        shorts, longs = short_flags(args), long_flags(args)
        if "D" in shorts or "M" in shorts or "C" in shorts:
            return "force-deleting or force-renaming a branch is not allowed"
        if ("d" in shorts or "--delete" in longs) and ("f" in shorts or "--force" in longs):
            return "force-deleting a branch is not allowed"
        return None
    if sub == "checkout":
        if "f" in short_flags(args) or "--force" in long_flags(args):
            return "git checkout --force discards local changes"
        if WHOLE_TREE & set(positionals(args, {"-b", "-B", "--orphan", "--conflict"})):
            return "git checkout . discards local changes"
        return None
    if sub == "restore":
        longs, shorts = long_flags(args), short_flags(args)
        staged_only = ("--staged" in longs or "S" in shorts) and not ("--worktree" in longs or "W" in shorts)
        if not staged_only and WHOLE_TREE & set(positionals(args, {"-s", "--source"})):
            return "git restore . discards local changes"
        return None

    expansion = alias_of(sub, git_dir) if depth < 5 else None
    if expansion:
        if expansion.startswith("!"):
            return check_command(expansion[1:], branch_of, alias_of, depth + 1)
        try:
            expanded = tokenise(expansion)
        except ValueError:
            return f"cannot read the git alias '{sub}'"
        return check_git([*(["-C", git_dir] if git_dir else []), *expanded, *args], branch_of, alias_of, depth + 1)
    return None


def check_command(command: str, branch_of: BranchLookup = current_branch,
                  alias_of: AliasLookup = git_alias, depth: int = 0) -> Optional[str]:
    """Return why the command is blocked, or None to allow it."""
    try:
        for _env, argv in iter_commands(command, depth):
            if is_git(argv[0]):
                reason = check_git(argv[1:], branch_of, alias_of, depth)
                if reason:
                    return reason
    except ValueError:
        return "the command could not be parsed safely" if "git" in command else None
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        print("git_guard: could not read the hook input; blocking to be safe.", file=sys.stderr)
        return 2
    if payload.get("tool_name", "Bash") not in ("Bash", "PowerShell"):
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    cwd = payload.get("cwd")
    if cwd and os.path.isdir(cwd):
        os.chdir(cwd)
    reason = check_command(command)
    if reason:
        print(f"Blocked by LDS git guardrail: {reason}. Command: {command}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
