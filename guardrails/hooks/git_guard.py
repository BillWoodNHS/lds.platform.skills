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
  - git options that run a local program or read a file outside the project
    (`--upload-pack`, `--receive-pack`, `--exec`, remote helpers `x::url`,
    `--recurse-submodules`, `commit -F ~/...`). git commit, push, fetch and
    pull run outside the sandbox, so the hook is what stops these.
  - gh: merging or approving a pull request however it is spelt, `gh alias`,
    `gh extension`, `gh auth` other than `status`, body files outside the
    project, and `gh api` calls other than reads and a short list of PR and
    issue writes (GH_API_WRITES)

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
import re
import subprocess
import sys
import tempfile
from typing import Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_parse import iter_commands, long_flags, positionals, short_flags, tokenise  # noqa: E402

PROTECTED_BRANCHES = {"main", "master"}
# git options that take a separate value.
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}
WHOLE_TREE = {".", ":/", ":/.", "*", "./"}
# git options that make push, fetch or pull run a local program.
RUNS_PROGRAM = ("--upload-pack", "--receive-pack", "--exec")

# The gh api writes that are allowed, as (method, endpoint). Any other call that is not a read is blocked.
_REPO = r"repos/[^/]+/[^/]+"
GH_API_WRITES = [(method, re.compile(f"{_REPO}/{path}")) for method, path in (
    ("POST", r"pulls"),
    ("PATCH", r"pulls/\d+"),
    ("POST", r"pulls/\d+/comments"),
    ("POST", r"pulls/\d+/comments/\d+/replies"),
    ("POST", r"pulls/\d+/requested_reviewers"),
    ("POST", r"pulls/\d+/reviews"),
    ("PATCH", r"pulls/comments/\d+"),
    ("POST", r"pulls/\d+/ccr/comments/\d+/resolve"),
    ("POST", r"pulls/\d+/ccr/(ready_for_review|convert_to_draft)"),
    ("POST", r"issues"),
    ("PATCH", r"issues/\d+"),
    ("POST", r"issues/\d+/comments"),
    ("PATCH", r"issues/comments/\d+"),
    ("POST", r"issues/\d+/labels"),
    ("DELETE", r"issues/\d+/labels/[^/]+"),
    ("POST", r"issues/\d+/sub_issues"),
    ("DELETE", r"issues/\d+/sub_issue"),
    ("POST", r"actions/runs/\d+/(rerun|rerun-failed-jobs)"),
)]
REVIEW_EVENTS_ALLOWED = {"COMMENT", "REQUEST_CHANGES"}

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


def file_outside_project(path: str) -> Optional[str]:
    """Why a command running outside the sandbox may not read this file, or None.

    Allowed: stdin (-), files in the project and files in the temporary folder.
    """
    if path == "-":
        return None
    if "$" in path or "`" in path:
        return f"cannot tell which file '{path}' is"
    real = os.path.realpath(os.path.expanduser(path))
    roots = {os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd(), tempfile.gettempdir(), "/tmp"}
    for root in roots:
        root = os.path.realpath(root)
        try:
            if os.path.commonpath([real, root]) == root:
                return None
        except ValueError:  # different drives on Windows
            continue
    return f"reading '{path}' from outside the project is not allowed, because this command runs outside the sandbox"


def flag_values(args: list[str], short: Optional[str], longs: tuple[str, ...]) -> list[str]:
    """Every value given to a flag: `--long v`, `--long=v`, `-s v`, `-sv`, or a cluster such as `-qs v`."""
    values = []
    for j, arg in enumerate(args):
        if arg == "--":
            break
        nxt = args[j + 1] if j + 1 < len(args) else None
        if arg in longs:
            if nxt is not None:
                values.append(nxt)
        elif any(arg.startswith(name + "=") for name in longs):
            values.append(arg.split("=", 1)[1])
        elif short and arg.startswith("-") and not arg.startswith("--") and short in arg[1:]:
            rest = arg[arg.index(short, 1) + 1:]
            if rest:
                values.append(rest)
            elif nxt is not None:
                values.append(nxt)
    return values


def check_remote_options(args: list[str]) -> Optional[str]:
    """Options of push, fetch and pull that run a local program or reach into submodules."""
    for arg in args:
        if arg == "--":
            break
        name, _, value = arg.partition("=")
        if name in RUNS_PROGRAM:
            return f"{name} runs a local program outside the sandbox"
        if name.startswith("--recurse-submodules") and value != "no":
            return "--recurse-submodules runs git in submodules outside the sandbox; leave it out"
    for word in positionals(args):
        if "::" in word:
            return "remote helpers (`helper::address`) run a local program outside the sandbox"
    return None


def check_commit(args: list[str]) -> Optional[str]:
    """git commit runs outside the sandbox, so the files it reads must be in the project."""
    paths = flag_values(args, "F", ("--file",)) + flag_values(args, "t", ("--template",))
    paths += flag_values(args, None, ("--pathspec-from-file",))
    for path in paths:
        reason = file_outside_project(path)
        if reason:
            return reason
    return None


def check_push(args: list[str], git_dir: Optional[str], branch_of: BranchLookup) -> Optional[str]:
    reason = check_remote_options(args)
    if reason:
        return reason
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
    if sub in ("fetch", "pull"):
        return check_remote_options(args)
    if sub == "commit":
        return check_commit(args)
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


def is_gh(word: str) -> bool:
    return os.path.basename(word).lower() in {"gh", "gh.exe"}


def approves(args: list[str]) -> bool:
    """Whether `gh pr review` arguments include --approve or -a (also in a cluster such as -ab)."""
    for arg in args:
        if arg == "--":
            break
        if arg.startswith("--approve"):
            return True
        if arg.startswith("-") and not arg.startswith("--"):
            for letter in arg[1:]:
                if letter == "a":
                    return True
                if letter in "bF":  # the rest of the cluster is this flag's value
                    break
    return False


GH_API_OPTS_WITH_VALUE = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "-H", "--header", "--input",
                          "--hostname", "-q", "--jq", "-t", "--template", "--cache", "-p", "--preview"}


def check_gh_api(args: list[str]) -> Optional[str]:
    pos = positionals(args, GH_API_OPTS_WITH_VALUE)
    if not pos:
        return None
    if any(a == "--hostname" or a.startswith("--hostname=") for a in args):
        return "gh api --hostname is not allowed"
    if "--verbose" in args:
        return "gh api --verbose prints request headers; leave it out"
    for header in flag_values(args, "H", ("--header",)):
        if "override" in header.lower():
            return "method-override headers are not allowed"
    raw = flag_values(args, "f", ("--raw-field",))
    typed = flag_values(args, "F", ("--field",))
    inputs = flag_values(args, None, ("--input",))
    for value in [f.partition("=")[2][1:] for f in typed if f.partition("=")[2].startswith("@")] + inputs:
        reason = file_outside_project(value)
        if reason:
            return reason
    methods = flag_values(args, "X", ("--method",))
    method = (methods[-1] if methods else ("POST" if raw or typed or inputs else "GET")).upper()

    endpoint = pos[0]
    if "://" in endpoint:
        return "gh api with a full URL is not allowed; give the path"
    path = endpoint.lstrip("/").split("?", 1)[0]
    if path == "graphql":
        return "gh api graphql is not allowed; use the REST API"
    if method in ("GET", "HEAD"):
        return None
    if "merge" in path.lower():
        return "merging through the API is not allowed"
    if not any(m == method and rx.fullmatch(path) for m, rx in GH_API_WRITES):
        return f"gh api {method} {path} is not on the list of allowed writes (GH_API_WRITES in git_guard.py)"
    if path.endswith("/reviews"):
        if inputs or any(f.partition("=")[2].startswith("@") for f in typed):
            return "give a review's event inline, so the hook can check that it is not an approval"
        for field in raw + typed:
            key, _, value = field.partition("=")
            if key == "event" and value.upper() not in REVIEW_EVENTS_ALLOWED:
                return "approving a pull request is not allowed"
    return None


def check_gh(argv: list[str]) -> Optional[str]:
    """argv starts after the `gh` word."""
    pos = positionals(argv, {"-R", "--repo"})
    if not pos:
        return None
    group, sub = pos[0], (pos[1] if len(pos) > 1 else "")
    if group in {"alias", "extension", "extensions", "ext"}:
        return f"gh {group} is not allowed: it can run any program"
    if group == "auth" and sub != "status":
        return "gh auth is not allowed, apart from `gh auth status`"
    if group == "api":
        return check_gh_api(argv[argv.index("api") + 1:])
    if group == "pr" and sub == "merge":
        return "merging a pull request is not allowed"
    if group == "pr" and sub == "review" and approves(argv):
        return "approving a pull request is not allowed"
    if group in {"pr", "issue"} and sub in {"create", "comment", "edit", "review"}:
        for path in flag_values(argv, "F", ("--body-file",)):
            reason = file_outside_project(path)
            if reason:
                return reason
    return None


def check_command(command: str, branch_of: BranchLookup = current_branch,
                  alias_of: AliasLookup = git_alias, depth: int = 0) -> Optional[str]:
    """Return why the command is blocked, or None to allow it."""
    try:
        for _env, argv in iter_commands(command, depth):
            if is_git(argv[0]):
                reason = check_git(argv[1:], branch_of, alias_of, depth)
            elif is_gh(argv[0]):
                reason = check_gh(argv[1:])
            else:
                reason = None
            if reason:
                return reason
    except ValueError:
        return "the command could not be parsed safely" if re.search(r"\b(git|gh)\b", command) else None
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
