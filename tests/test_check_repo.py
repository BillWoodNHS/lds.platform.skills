"""Tests for scripts/check_repo.py. Run with: python -m unittest discover tests"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_repo  # noqa: E402

GOOD_SKILL = """---
name: example
description: Do one thing. Use when asked for it. Do not use for anything else.
---

Body.
"""


class RepoTree:
    def __init__(self, root: Path):
        self.root = root
        self.write(".claude-plugin/marketplace.json", json.dumps(
            {"name": "m", "owner": {"name": "o"},
             "plugins": [{"name": "p", "source": "./p"}]}))
        self.write("p/.claude-plugin/plugin.json", json.dumps({"name": "p", "version": "0.0.0"}))
        self.write("p/skills/example/SKILL.md", GOOD_SKILL)

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class CheckRepoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tree = RepoTree(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def errors(self):
        return check_repo.check(self.tree.root)

    def test_good_tree_passes(self):
        self.assertEqual(self.errors(), [])

    def test_real_repo_passes(self):
        self.assertEqual(check_repo.check(Path(__file__).resolve().parent.parent), [])

    def test_missing_negative_clause_fails(self):
        self.tree.write("p/skills/example/SKILL.md",
                        "---\nname: example\ndescription: Use when asked.\n---\nBody.\n")
        self.assertIn("when not to use", " ".join(self.errors()))

    def test_manual_only_skill_needs_no_negative_clause(self):
        self.tree.write("p/skills/example/SKILL.md",
                        "---\nname: example\ndescription: Use when asked.\n"
                        "disable-model-invocation: true\n---\nBody.\n")
        self.assertEqual(self.errors(), [])

    def test_name_must_match_folder(self):
        self.tree.write("p/skills/example/SKILL.md", GOOD_SKILL.replace("name: example", "name: other"))
        self.assertIn("folder name", " ".join(self.errors()))

    def test_missing_frontmatter_fails(self):
        self.tree.write("p/skills/example/SKILL.md", "No frontmatter.\n")
        self.assertIn("no frontmatter", " ".join(self.errors()))

    def test_long_skill_fails(self):
        self.tree.write("p/skills/example/SKILL.md", GOOD_SKILL + "word " * 600)
        self.assertIn("keep a skill under", " ".join(self.errors()))

    def test_unlisted_plugin_fails(self):
        self.tree.write("q/.claude-plugin/plugin.json", json.dumps({"name": "q", "version": "0.0.0"}))
        self.assertIn("not listed", " ".join(self.errors()))

    def test_plugin_versions_must_match(self):
        self.tree.write(".claude-plugin/marketplace.json", json.dumps(
            {"name": "m", "owner": {"name": "o"},
             "plugins": [{"name": "p", "source": "./p"}, {"name": "q", "source": "./q"}]}))
        self.tree.write("q/.claude-plugin/plugin.json", json.dumps({"name": "q", "version": "0.1.0"}))
        self.tree.write("q/skills/example/SKILL.md", GOOD_SKILL)
        self.assertIn("share the repo version", " ".join(self.errors()))

    def test_manifest_name_must_match_marketplace(self):
        self.tree.write("p/.claude-plugin/plugin.json", json.dumps({"name": "x", "version": "0.0.0"}))
        self.assertIn("!= marketplace name", " ".join(self.errors()))


if __name__ == "__main__":
    unittest.main()
