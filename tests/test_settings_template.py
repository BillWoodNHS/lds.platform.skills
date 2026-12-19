"""Tests for guardrails/settings.template.json. Run with: python -m unittest discover -s tests"""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "guardrails" / "settings.template.json"
HOOKS = REPO / "guardrails" / "hooks"
GIT_BASH = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
# On Windows, Claude Code runs hooks in Git Bash; `bash` on PATH may be WSL's instead.
BASH = str(GIT_BASH) if sys.platform == "win32" and GIT_BASH.exists() else shutil.which("bash")


def load():
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


class TemplateShapeTests(unittest.TestCase):
    def test_hooks_cover_bash_and_powershell(self):
        entries = load()["hooks"]["PreToolUse"]
        self.assertEqual([e["matcher"] for e in entries], ["Bash|PowerShell"])
        commands = [h["command"] for h in entries[0]["hooks"]]
        for script in ("git_guard.py", "dbt_guard.py"):
            self.assertTrue(any(f".claude/hooks/{script}" in c for c in commands), script)
            self.assertTrue((HOOKS / script).exists(), script)
        self.assertTrue((HOOKS / "shell_parse.py").exists())

    def test_sandbox_is_on_and_fails_closed(self):
        sandbox = load()["sandbox"]
        self.assertIs(sandbox["enabled"], True)
        self.assertIs(sandbox["failIfUnavailable"], True)
        self.assertIs(sandbox["allowUnsandboxedCommands"], False)
        self.assertIn("*.snowflakecomputing.com", sandbox["network"]["deniedDomains"])
        self.assertIn("~/.snowflake", sandbox["filesystem"]["denyRead"])

    def test_only_named_git_and_gh_commands_leave_the_sandbox(self):
        # They need the developer's signing key and GitHub login; git_guard.py still checks them.
        sandbox = load()["sandbox"]
        self.assertEqual(sandbox["excludedCommands"], [
            "git commit *", "git push *", "git fetch *", "git pull *",
            "gh api *",
            "gh pr create *", "gh pr view *", "gh pr list *", "gh pr diff *", "gh pr checks *",
            "gh pr comment *", "gh pr edit *", "gh pr ready *", "gh pr review *",
            "gh issue create *", "gh issue view *", "gh issue list *", "gh issue comment *", "gh issue edit *",
            "gh run view *", "gh run list *",
        ])
        self.assertIs(sandbox["allowUnsandboxedCommands"], False)
        # Never the whole of gh, nor the parts of it that run other programs.
        for pattern in sandbox["excludedCommands"]:
            self.assertNotIn(pattern.split(" *")[0], {"gh", "gh alias", "gh extension", "gh auth", "gh pr merge"})

    def test_sandboxed_commands_cannot_change_guardrail_or_git_config(self):
        # Excluded git commands run .git/hooks and read .git/config outside the sandbox.
        self.assertEqual(load()["sandbox"]["filesystem"]["denyWrite"], [
            "./.claude", "./.git/hooks", "./.git/config", "./.gitleaks.toml",
            "./.pre-commit-config.yaml", "./.github/workflows/secrets-scan.yml",
        ])
        deny = set(load()["permissions"]["deny"])
        self.assertIn("Edit(.git/hooks/**)", deny)
        self.assertIn("Edit(.git/config)", deny)

    def test_key_deny_rules(self):
        deny = set(load()["permissions"]["deny"])
        for rule in ("Read(~/.snowflake/**)", "Read(**/*.p8)", "Bash(snowsql *)", "PowerShell(snowsql *)",
                     "Bash(gh pr merge *)", "Bash(gh api *merge*)", "Edit(.claude/**)"):
            self.assertIn(rule, deny)

    def test_project_env_files_are_denied_in_the_sandbox_too(self):
        # `./` is the project root for sandbox paths in project settings. On Linux and WSL2 a sandbox
        # wildcard works only after the first directory name of the resolved path, which `./` gives.
        deny_read = load()["sandbox"]["filesystem"]["denyRead"]
        for entry in ("./**/.env", "./**/.env.*"):
            self.assertIn(entry, deny_read)

    def test_every_credential_read_rule_is_in_the_sandbox_too(self):
        # PRD 5.2.4: each Read(...) deny rule has a sandbox.filesystem.denyRead entry, so sandboxed
        # commands the deny rules cannot see (grep -r, a Python script) cannot read the file either.
        # Project files use `./**/` (the project root, then any folder); home paths name the folder.
        home_folders = {"~/.snowflake/**": "~/.snowflake", "~/.ssh/**": "~/.ssh"}
        expected = []
        for rule in load()["permissions"]["deny"]:
            if rule.startswith("Read("):
                pattern = rule[len("Read("):-1]
                expected.append("./" + pattern if pattern.startswith("**/") else home_folders.get(pattern, pattern))
        self.assertEqual(sorted(expected), sorted(load()["sandbox"]["filesystem"]["denyRead"]))
        for entry in ("./**/*.p8", "./**/*.pem", "./**/*.key"):
            self.assertIn(entry, load()["sandbox"]["filesystem"]["denyRead"])

    def test_powershell_tool_is_denied(self):
        # Claude Code must run in WSL2 (PRD 5.5), where it uses Bash. A bare tool name as a deny rule
        # removes the tool (https://code.claude.com/docs/en/permissions, "Match all uses of a tool").
        # The hooks still run for PowerShell, as a second layer if the rule is ever removed.
        self.assertIn("PowerShell", load()["permissions"]["deny"])
        self.assertEqual(load()["hooks"]["PreToolUse"][0]["matcher"], "Bash|PowerShell")
        self.assertNotIn("Bash", load()["permissions"]["deny"])

    def test_no_write_path_rules(self):
        # Claude Code does not enforce Write(...) path rules; Edit(...) covers writes.
        self.assertFalse([r for r in load()["permissions"]["deny"] if r.startswith("Write(")])


def gitignore_regex(pattern):
    """Compile a project-relative path pattern as Claude Code's Read rules do (gitignore syntax).

    https://code.claude.com/docs/en/permissions, "How path patterns match": `*` matches within one
    path segment, `**` across directories, and `Read(.env)` and `Read(**/.env)` are equivalent and
    match at any depth under the directory the rule anchors at. As in gitignore, `*` also matches
    a leading dot.
    """
    if pattern.startswith("./"):
        # The documented example: `Read(./.env)` matches the `.env` in the current directory.
        pattern = pattern[2:]
    elif "/" not in pattern.rstrip("/"):
        pattern = "**/" + pattern
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:[^/]+/)*", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def project_read_patterns():
    """The template's Read deny patterns that are relative to the project (not ~/ or //)."""
    rules = [r[len("Read("):-1] for r in load()["permissions"]["deny"] if r.startswith("Read(")]
    return [p for p in rules if not p.startswith(("~/", "//"))]


def denied(path, patterns):
    return any(gitignore_regex(p).match(path) for p in patterns)


class EnvFileDenyTests(unittest.TestCase):
    """Issue #50: `.env` and `.env.*` are unreadable in every folder; `env.example` stays readable."""

    DENIED = (".env", ".env.local", ".env.prod", ".env.example",
              "transform/.env", "transform/.env.local",
              "dbt/projects/lds_core/.env", "dbt/projects/lds_core/.env.dev",
              "a/b/c/d/.env")
    READABLE = ("env.example", "transform/env.example", "dbt/projects/lds_core/env.example",
                "transform/dbt_project.yml", "transform/my.env.yml",
                ".environment", "README.md")

    def test_matcher_follows_the_documented_examples(self):
        self.assertTrue(gitignore_regex(".env").match("transform/.env"))
        self.assertTrue(gitignore_regex("**/.env").match(".env"))
        self.assertFalse(gitignore_regex("src/*.ts").match("src/a/b.ts"))
        self.assertTrue(gitignore_regex("src/**/*.ts").match("src/a/b.ts"))
        self.assertTrue(gitignore_regex("./.env").match(".env"))
        self.assertFalse(gitignore_regex("./.env").match("transform/.env"))

    def test_env_rules_are_explicit_about_depth(self):
        deny = load()["permissions"]["deny"]
        self.assertIn("Read(**/.env)", deny)
        self.assertIn("Read(**/.env.*)", deny)
        self.assertNotIn("Read(./.env)", deny)
        self.assertNotIn("Read(./.env.*)", deny)

    def test_env_files_are_denied_in_every_folder(self):
        for patterns in (project_read_patterns(), load()["sandbox"]["filesystem"]["denyRead"]):
            for path in self.DENIED:
                with self.subTest(path=path, patterns=patterns):
                    self.assertTrue(denied(path, patterns))

    def test_env_example_and_other_files_stay_readable(self):
        for patterns in (project_read_patterns(),
                         [p for p in load()["sandbox"]["filesystem"]["denyRead"] if p.startswith("./")]):
            for path in self.READABLE:
                with self.subTest(path=path, patterns=patterns):
                    self.assertFalse(denied(path, patterns))

    def test_envrc_and_key_files_are_denied_in_every_folder(self):
        # Issue #55: direnv's .envrc often holds secrets, and *.key, *.p8 and *.pem are private keys. The hook blocks
        # them as git and gh input too, so the template and git_guard.CREDENTIAL_FILES agree.
        deny = load()["permissions"]["deny"]
        self.assertIn("Read(**/.envrc)", deny)
        self.assertIn("Read(**/*.key)", deny)
        for patterns in (project_read_patterns(), load()["sandbox"]["filesystem"]["denyRead"]):
            for path in (".envrc", "transform/.envrc", "dbt/projects/lds_core/.envrc",
                         "rsa_example.key", "certs/example.key", "rsa_example.p8", "keys/snowflake_example.p8",
                         "example.pem", "certs/ca_example.pem"):
                with self.subTest(path=path, patterns=patterns):
                    self.assertTrue(denied(path, patterns))
            for path in ("envrc.example", "transform/keys.md", "docs/keyboard.md", "docs/p8.md", "pem.txt"):
                with self.subTest(path=path, patterns=patterns):
                    self.assertFalse(denied(path, [p for p in patterns if not p.startswith("~")]))

    def test_gitignore_keeps_env_files_out_and_env_example_in(self):
        lines = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".env", lines)
        self.assertIn(".env.*", lines)
        self.assertFalse(denied("transform/env.example", [l for l in lines if l and not l.startswith("#")]))


@unittest.skipUnless(BASH, "bash is not installed")
class LauncherTests(unittest.TestCase):
    """Run each hook's launcher command as Claude Code would: it must fail closed."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)
        (self.project / ".claude" / "hooks").mkdir(parents=True)
        for script in ("git_guard.py", "dbt_guard.py", "shell_parse.py"):
            shutil.copy(HOOKS / script, self.project / ".claude" / "hooks" / script)
        self.commands = {h["command"].split(".claude/hooks/")[1].split('"')[0]: h["command"]
                         for h in load()["hooks"]["PreToolUse"][0]["hooks"]}

    def tearDown(self):
        self._tmp.cleanup()

    def run_launcher(self, script, command, path=None):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.project)})
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.project)}
        if path is not None:
            env["PATH"] = path
        return subprocess.run([BASH, "-c", self.commands[script]], input=payload, capture_output=True, text=True, env=env)

    def test_safe_command_is_allowed(self):
        self.assertEqual(self.run_launcher("git_guard.py", "git status").returncode, 0)
        self.assertEqual(self.run_launcher("dbt_guard.py", "ls").returncode, 0)

    def test_dangerous_command_is_blocked_with_hook_message(self):
        result = self.run_launcher("git_guard.py", "git reset --hard")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Blocked by LDS git guardrail", result.stderr)
        self.assertNotIn("blocking to be safe", result.stderr)

    @unittest.skipIf(sys.platform == "win32", "PATH isolation is POSIX-only here")
    def test_missing_python_blocks(self):
        empty = self.project / "empty-bin"
        empty.mkdir()
        result = self.run_launcher("git_guard.py", "git status", path=str(empty))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Python 3 was not found", result.stderr)

    @unittest.skipIf(sys.platform == "win32", "uses a POSIX shell script as a fake python")
    def test_crashing_hook_blocks(self):
        fake_bin = self.project / "fake-bin"
        fake_bin.mkdir()
        fake = fake_bin / "python3"
        fake.write_text("#!/bin/sh\necho 'Traceback: boom' >&2\nexit 1\n", encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        result = self.run_launcher("git_guard.py", "git status", path=f"{fake_bin}{os.pathsep}/usr/bin{os.pathsep}/bin")
        self.assertEqual(result.returncode, 2)
        self.assertIn("failed (exit 1); blocking to be safe", result.stderr)


if __name__ == "__main__":
    unittest.main()
