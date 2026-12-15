"""This repo runs under the guardrails it ships. These tests stop the two drifting apart."""

import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read(rel):
    return (REPO / rel).read_text(encoding="utf-8")


class DogfoodTests(unittest.TestCase):
    def test_settings_match_template(self):
        # Identical except that hooks run from guardrails/hooks/ here, not copies in .claude/hooks/.
        template = read("guardrails/settings.template.json").replace(
            "$CLAUDE_PROJECT_DIR/.claude/hooks/", "$CLAUDE_PROJECT_DIR/guardrails/hooks/")
        self.assertEqual(json.loads(read(".claude/settings.json")), json.loads(template))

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


if __name__ == "__main__":
    unittest.main()
