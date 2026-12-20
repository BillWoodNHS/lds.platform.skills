"""Shared shell-command parsing for the LDS guardrail hooks.

Turns a Bash command string into the simple commands it would run, so hooks
judge commands rather than matching text. It looks inside chained commands,
`bash -c`, `eval`, `$(...)` and backticks; it drops redirections and the
bodies of here-documents (which are data, often commit messages). For hooks
that need a command to run on its own, it also reports a command's
redirections and the command substitutions the shell would really run.

Standard-library Python 3 only. Not a hook itself.
"""

from __future__ import annotations

import os
import re
import shlex
from typing import Iterator, Optional

WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "xargs", "builtin", "timeout", "stdbuf", "noglob"}
# Wrapper options that take a separate value, so `nice -n 10 git push` is seen as git.
WRAPPER_OPTS_WITH_VALUE = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-T", "-U",
             "--user", "--group", "--host", "--prompt", "--chdir", "--role", "--type", "--other-user"},
    "env": {"-u", "--unset", "-C", "--chdir"},
    "nice": {"-n", "--adjustment"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
    "xargs": {"-a", "-d", "-E", "-I", "-L", "-n", "-P", "-s", "--arg-file", "--delimiter", "--max-args",
              "--max-procs", "--max-chars", "--max-lines", "--replace", "--eof", "--process-slot-var"},
}
# Wrappers whose first arguments are not the command: timeout's duration.
WRAPPER_POSITIONALS = {"timeout": 1}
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
    if pending:
        # A here-document that never ends, or `<<WORD` inside quotes: the hook cannot tell what is data.
        raise ValueError("here-document without its end line")
    return "\n".join(out)


# A backslash at the end of a line, not itself escaped: the shell joins the two lines.
LINE_CONTINUATION = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")


def tokenise(command: str, powershell: bool = False) -> list[str]:
    """Split a command into words and operators. PowerShell has no backslash escape or line continuation."""
    if not powershell:
        command = LINE_CONTINUATION.sub(r"\1", command)
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    if powershell:
        lexer.escape = ""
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


def redirections(tokens: list[str]) -> list[tuple[str, str, str]]:
    """Every redirection in a tokenised simple command, as (file descriptor, operator, target).

    `2>&1` gives ("2", ">&", "1"); `< .env` gives ("", "<", ".env"); `<<'EOF'` gives ("", "<<", "EOF").
    """
    out = []
    for j, token in enumerate(tokens):
        if token and set(token) <= set(";&|()<>") and ("<" in token or ">" in token):
            fd = tokens[j - 1] if j and tokens[j - 1].isdigit() else ""
            out.append((fd, token, tokens[j + 1] if j + 1 < len(tokens) else ""))
    return out


def is_fd_duplicate(redirection: tuple[str, str, str]) -> bool:
    """Whether a redirection only copies a file descriptor, as `2>&1` and `>&2` do."""
    _fd, op, target = redirection
    return op in (">&", "<&") and target.isdigit()


def split_prefixes(argv: list[str]) -> tuple[dict[str, str], list[str]]:
    """Split leading VAR=value assignments and wrappers (sudo, env, timeout ...) from the command.

    Returns the assignments, so a hook can see `DBT_TARGET=prod dbt build`. `env -S 'cmd args'`
    is split as env would split it. Raises ValueError when that string cannot be split.
    """
    env, i = {}, 0
    while i < len(argv):
        word = argv[i]
        name, eq, value = word.partition("=")
        if eq and not word.startswith("-") and name.isidentifier():
            env[name] = value
            i += 1
        elif os.path.basename(word) in WRAPPERS:
            wrapper = os.path.basename(word)
            with_value = WRAPPER_OPTS_WITH_VALUE.get(wrapper, set())
            i += 1
            while i < len(argv) and argv[i].startswith("-"):
                opt = argv[i]
                if opt == "--":
                    i += 1
                    break
                if wrapper == "env" and (opt in ("-S", "--split-string") or opt.startswith(("-S", "--split-string="))):
                    if opt in ("-S", "--split-string"):
                        script, rest = (argv[i + 1] if i + 1 < len(argv) else ""), argv[i + 2:]
                    else:
                        script, rest = opt.split("=", 1)[1] if opt.startswith("--") else opt[2:], argv[i + 1:]
                    argv, i = [*argv[:i], *shlex.split(script), *rest], i
                    break
                i += 2 if opt in with_value else 1
            i += WRAPPER_POSITIONALS.get(wrapper, 0)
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


def iter_commands(command: str, depth: int = 0, stripped: bool = False,
                  powershell: bool = False) -> Iterator[tuple[dict[str, str], list[str]]]:
    """Yield (inline environment, argv) for every simple command the string would run.

    Raises ValueError when the command cannot be tokenised (for example an
    unclosed quote). Callers decide whether that is safe. PowerShell has no
    here-documents, so with powershell=True every line is read as commands.
    """
    if not stripped and not powershell:  # a $(...) found below has had its here-document bodies removed already
        command = strip_heredocs(command)
    for argv in segments(tokenise(command, powershell)):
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
            yield from iter_commands(command[start + len(opener):end], depth + 1, stripped=True, powershell=powershell)
            start = command.find(opener, end + 1)


def _closing_paren(text: str, start: int) -> int:
    """The index of the `)` that closes a `$(` whose contents begin at start."""
    depth, i, quote = 1, start, None
    while i < len(text):
        c = text[i]
        if quote == "'":
            quote = None if c == "'" else quote
        elif c == "\\":
            i += 1
        elif c in "'\"" and quote is None:
            quote = c
        elif c == '"' and quote == '"':
            quote = None
        elif quote is None and c == "(":
            depth += 1
        elif quote is None and c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unclosed $(")


def substitutions(command: str) -> list[str]:
    """The text of each command substitution, `$(...)` or backticks, that the shell would run.

    Unlike the search in iter_commands, this one skips text in single quotes, where `$(` and
    backticks are only characters (a commit message such as 'Fix `foo`'). Here-document bodies
    are removed first. Raises ValueError when a substitution is not closed.
    """
    text, out, i, quote = strip_heredocs(command), [], 0, None
    while i < len(text):
        c = text[i]
        if quote == "'":
            quote = None if c == "'" else quote
        elif c == "\\":
            i += 1
        elif c == "'" and quote is None:
            quote = "'"
        elif c == '"':
            quote = None if quote == '"' else '"'
        elif text.startswith("$(", i):
            end = _closing_paren(text, i + 2)
            out.append(text[i + 2:end])
            i = end
        elif c == "`":
            end = text.find("`", i + 1)
            if end == -1:
                raise ValueError("unclosed backtick")
            out.append(text[i + 1:end])
            i = end
        i += 1
    return out


def expansions(command: str, powershell: bool = False) -> tuple[list[tuple[str, str]], str]:
    """The expansions the shell would make in a command, and the command with its quoted text masked.

    Returns ([(kind, text)], unquoted). kind is "substitution" for `$(...)` or backticks (text is
    what would run), "parameter" for any other `$` the shell expands (`$X`, `${X:-e}`, `$'\\x41'`,
    `$((1))`) and "escape" for a PowerShell backtick. unquoted is the command (here-document bodies
    removed, for Bash) with every quoted or escaped character and every expansion replaced by `_`,
    so a caller can look for unquoted braces, globs or commas. Raises ValueError when a
    substitution is not closed.
    """
    text = command if powershell else strip_heredocs(command)
    found, mask, i, quote = [], [], 0, None
    escape = "`" if powershell else "\\"
    while i < len(text):
        c = text[i]
        if quote == "'":
            quote = None if c == "'" else quote
            mask.append("_")
        elif c == escape:
            if powershell:
                found.append(("escape", text[i:i + 2]))
            mask.append("_" * len(text[i:i + 2]))
            i += 1
        elif c == "'" and quote is None:
            quote = "'"
            mask.append("_")
        elif c == '"':
            quote = None if quote == '"' else '"'
            mask.append("_")
        elif text.startswith("$(", i) and not text.startswith("$((", i):
            end = _closing_paren(text, i + 2)
            found.append(("substitution", text[i + 2:end]))
            mask.append("_" * (end + 1 - i))
            i = end
        elif c == "$" and i + 1 < len(text) and (text[i + 1].isalnum() or text[i + 1] in "_{(@*#?$!-'\""):
            if not (quote == '"' and text[i + 1] in "'\""):  # "a$'b" and "cost $" are literal
                found.append(("parameter", text[i:i + 2]))
            mask.append("_")
        elif c == "`" and not powershell:
            end = text.find("`", i + 1)
            if end == -1:
                raise ValueError("unclosed backtick")
            found.append(("substitution", text[i + 1:end]))
            mask.append("_" * (end + 1 - i))
            i = end
        else:
            mask.append(c if quote is None else "_")
        i += 1
    return found, "".join(mask)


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
