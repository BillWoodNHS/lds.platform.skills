"""This repo runs under the guardrails it ships. These tests stop the two drifting apart."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GIT_BASH = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
# On Windows, Claude Code runs hooks in Git Bash; `bash` on PATH may be WSL's instead.
BASH = str(GIT_BASH) if sys.platform == "win32" and GIT_BASH.exists() else shutil.which("bash")


def read(rel):
    return (REPO / rel).read_text(encoding="utf-8")


# Here the hooks and gitleaks rules live in guardrails/, so this repo also protects them there.
EXTRA_DENY = ["Edit(guardrails/hooks/**)", "Edit(guardrails/gitleaks.toml)"]
EXTRA_DENY_WRITE = ["./guardrails/hooks", "./guardrails/gitleaks.toml"]


def expected_settings():
    """The template, with hooks run from guardrails/hooks/ and this repo's extra protections."""
    settings = json.loads(read("guardrails/settings.template.json").replace(
        "$CLAUDE_PROJECT_DIR/.claude/hooks/", "$CLAUDE_PROJECT_DIR/guardrails/hooks/"))
    settings["permissions"]["deny"] += EXTRA_DENY
    settings["sandbox"]["filesystem"]["denyWrite"] += EXTRA_DENY_WRITE
    return settings


class DogfoodTests(unittest.TestCase):
    def test_settings_match_template(self):
        self.assertEqual(json.loads(read(".claude/settings.json")), expected_settings())

    def test_this_repos_hooks_and_gitleaks_rules_are_protected(self):
        settings = json.loads(read(".claude/settings.json"))
        for rule in EXTRA_DENY:
            self.assertIn(rule, settings["permissions"]["deny"])
        for path in EXTRA_DENY_WRITE:
            self.assertIn(path, settings["sandbox"]["filesystem"]["denyWrite"])

    def test_secrets_scan_workflow_matches_template(self):
        self.assertEqual(read(".github/workflows/secrets-scan.yml"), read("guardrails/workflows/secrets-scan.yml"))

    def test_pre_commit_uses_shipped_gitleaks_entry(self):
        snippet = [line for line in read("guardrails/pre-commit-gitleaks.yaml").splitlines()
                   if line.strip() and not line.lstrip().startswith("#")]
        config = read(".pre-commit-config.yaml")
        for line in snippet:
            self.assertIn(line, config)

    def test_gitleaks_config_extends_shipped_rules(self):
        self.assertIn('path = "guardrails/gitleaks.toml"', read(".gitleaks.toml"))


@unittest.skipUnless(BASH, "bash is not installed")
class OwnSettingsRunHooksTests(unittest.TestCase):
    """Run the hook commands in this repo's own .claude/settings.json, as Claude Code would here."""

    def setUp(self):
        hooks = json.loads(read(".claude/settings.json"))["hooks"]["PreToolUse"][0]["hooks"]
        self.commands = [h["command"] for h in hooks]

    def run_hooks(self, command):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(REPO)})
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(REPO)}
        return [subprocess.run([BASH, "-c", c], input=payload, capture_output=True, text=True, env=env)
                for c in self.commands]

    def test_safe_command_passes_every_hook(self):
        for result in self.run_hooks("git status"):
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_dangerous_commands_are_blocked_by_the_hooks(self):
        for command, message in (("git push origin main", "Blocked by LDS git guardrail"),
                                 ("dbt run --target prod", "Blocked by LDS dbt guardrail")):
            results = self.run_hooks(command)
            blocked = [r for r in results if r.returncode == 2]
            self.assertTrue(blocked, command)
            for r in blocked:
                self.assertIn(message, r.stderr)
                self.assertNotIn("blocking to be safe", r.stderr)


if __name__ == "__main__":
    unittest.main()
