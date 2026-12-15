"""Shared shell-command parsing for the LDS guardrail hooks.

Turns a Bash command string into the simple commands it would run, so hooks
judge commands rather than matching text. It looks inside chained commands,
`bash -c`, `eval`, `$(...)` and backticks; it drops redirections and the
bodies of here-documents (which are data, often commit messages).

Standard-library Python 3 only. Not a hook itself.
"""

from __future__ import annotations

import os
import re
import shlex
from typing import Iterator, Optional

WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "xargs", "builtin"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
MAX_DEPTH = 5
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def strip_heredocs(command: str) -> str:
    """Remove here-document bodies, which are data (often commit messages), not commands."""
    lines, out, pending = command.replace("\r\n", "\n").split("\n"), [], []
    for line in lines:
        if pending:
            strip_tabs, delimiter = pending[0]
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                pending.pop(0)
            continue
        out.append(line)
        pending.extend((m.group(1) == "-", m.group(3)) for m in HEREDOC.finditer(line))
    return "\n".join(out)


def tokenise(command: str) -> list[str]:
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def segments(tokens: list[str]) -> list[list[str]]:
    """Split tokens into simple commands, dropping redirections such as 2>&1 or > file."""
    out, current, skip_next = [], [], False
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token and set(token) <= set(";&|()<>"):
            if "<" in token or ">" in token:
                if current and current[-1].isdigit():
                    current.pop()
                skip_next = True
                continue
            if current:
                out.append(current)
            current = []
        else:
            current.append(token)
    if current:
        out.append(current)
    return out


def split_prefixes(argv: list[str]) -> tuple[dict[str, str], list[str]]:
    """Split leading VAR=value assignments and wrappers (sudo, env ...) from the command.

    Returns the assignments, so a hook can see `DBT_TARGET=prod dbt build`.
    """
    env, i = {}, 0
    while i < len(argv):
        word = argv[i]
        name, eq, value = word.partition("=")
        if eq and not word.startswith("-") and name.isidentifier():
            env[name] = value
            i += 1
        elif os.path.basename(word) in WRAPPERS:
            i += 1
            while i < len(argv) and argv[i].startswith("-"):
                i += 1
        else:
            break
    return env, argv[i:]


def shell_c_argument(args: list[str]) -> Optional[str]:
    """The script passed to `bash -c` (or -lc, -ec ...), or None."""
    for j, arg in enumerate(args):
        if not arg.startswith("-") or arg.startswith("--"):
            return None
        if "c" in arg[1:]:
            return args[j + 1] if j + 1 < len(args) else None
    return None


def iter_commands(command: str, depth: int = 0) -> Iterator[tuple[dict[str, str], list[str]]]:
    """Yield (inline environment, argv) for every simple command the string would run.

    Raises ValueError when the command cannot be tokenised (for example an
    unclosed quote). Callers decide whether that is safe.
    """
    command = strip_heredocs(command)
    for argv in segments(tokenise(command)):
        env, argv = split_prefixes(argv)
        if not argv:
            continue
        head = os.path.basename(argv[0])
        if head in SHELLS or head == "eval":
            inner = " ".join(argv[1:]) if head == "eval" else shell_c_argument(argv[1:])
            if inner and depth < MAX_DEPTH:
                yield from iter_commands(inner, depth + 1)
            continue
        yield env, argv
    # Command substitutions: $(...) and backticks hide commands inside words.
    for opener, closer in (("$(", ")"), ("`", "`")):
        start = command.find(opener)
        while start != -1 and depth < MAX_DEPTH:
            end = command.find(closer, start + len(opener))
            if end == -1:
                break
            yield from iter_commands(command[start + len(opener):end], depth + 1)
            start = command.find(opener, end + 1)


def short_flags(args: list[str]) -> set[str]:
    """Single-letter flags, with clusters such as -fdx split up."""
    flags = set()
    for arg in args:
        if arg == "--":
            break
        if arg.startswith("-") and not arg.startswith("--") and len(arg) > 1:
            flags.update(arg[1:])
    return flags


def long_flags(args: list[str]) -> set[str]:
    flags = set()
    for arg in args:
        if arg == "--":
            break
        if arg.startswith("--"):
            flags.add(arg.split("=", 1)[0])
    return flags


def positionals(args: list[str], with_value: frozenset[str] | set[str] = frozenset()) -> list[str]:
    out, skip, after_dashdash = [], False, False
    for arg in args:
        if skip:
            skip = False
        elif after_dashdash:
            out.append(arg)
        elif arg == "--":
            after_dashdash = True
        elif arg.startswith("-"):
            skip = arg in with_value
        else:
            out.append(arg)
    return out


def option_value(args: list[str], *names: str) -> Optional[str]:
    """The value of the last `--name value`, `--name=value` or `-n value` option, or None."""
    value = None
    for j, arg in enumerate(args):
        if arg == "--":
            break
        for name in names:
            if arg == name and j + 1 < len(args):
                value = args[j + 1]
            elif name.startswith("--") and arg.startswith(name + "="):
                value = arg.split("=", 1)[1]
    return value
