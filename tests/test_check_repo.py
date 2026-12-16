"""Tests for scripts/check_repo.py. Run with: python -m unittest discover tests"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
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
        # The real standards and everything they name as an enforcer.
        for rel in ("standards/dbt.md", "guardrails/settings.template.json",
                    "guardrails/hooks/dbt_guard.py", "guardrails/hooks/git_guard.py",
                    "guardrails/hooks/shell_parse.py",
                    ".github/workflows/checks.yml", ".github/workflows/secrets-scan.yml",
                    "guardrails/workflows/secrets-scan.yml"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / rel, root / rel)

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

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
        self.assertEqual(check_repo.check(REPO), [])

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



def section(text: str, rule: str) -> str:
    """The text of one rule in standards/dbt.md, from its heading to the next."""
    start = text.index(f"### {rule}: ")
    end = text.find("\n### ", start + 1)
    return text[start:] if end == -1 else text[start:end]


class StandardsTests(unittest.TestCase):
    """Mutations of the real standards/dbt.md, each of which must fail the check."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tree = RepoTree(Path(self._tmp.name))
        self.text = self.tree.read("standards/dbt.md")

    def tearDown(self):
        self._tmp.cleanup()

    def errors_after(self, old: str, new: str, rel: str = "standards/dbt.md") -> str:
        text = self.tree.read(rel)
        self.assertIn(old, text, "the mutation must change something")
        self.tree.write(rel, text.replace(old, new, 1))
        return " ".join(check_repo.check(self.tree.root))

    def test_every_prd_rule_is_in_the_real_standards(self):
        for rule in check_repo.PRD_RULES:
            self.assertIn(f"### {rule}: ", self.text)

    def test_removed_rule_fails(self):
        for rule in check_repo.PRD_RULES:
            with self.subTest(rule=rule):
                self.tree.write("standards/dbt.md", self.text)
                errors = self.errors_after(section(self.text, rule), "")
                self.assertIn(f"PRD 5.7 rule '{rule}'", errors)

    def test_renamed_rule_id_fails(self):
        self.assertIn("PRD 5.7 rule 'sqlfluff'",
                      self.errors_after("### sqlfluff: ", "### lint: "))

    def test_missing_standards_file_fails(self):
        (self.tree.root / "standards/dbt.md").unlink()
        self.assertIn("standards/dbt.md: cannot read", " ".join(check_repo.check(self.tree.root)))

    def test_blank_enforcer_fails(self):
        old = section(self.text, "contracts")
        new = old.replace("**Enforced by:** review", "**Enforced by:**")
        self.assertIn("rule 'contracts' has no '**Enforced by:**'", self.errors_after(old, new))

    def test_missing_enforced_by_line_fails(self):
        old = section(self.text, "contracts")
        new = old.replace("**Enforced by:** review\n", "")
        self.assertIn("rule 'contracts' has no '**Enforced by:**'", self.errors_after(old, new))

    def test_unknown_enforcer_kind_fails(self):
        old = section(self.text, "contracts")
        new = old.replace("**Enforced by:** review", "**Enforced by:** someone checks")
        self.assertIn("enforcer 'someone checks' is not one of", self.errors_after(old, new))

    def test_missing_hook_fails(self):
        errors = self.errors_after("hook `guardrails/hooks/dbt_guard.py`",
                                   "hook `guardrails/hooks/no_such_guard.py`")
        self.assertIn("hook 'guardrails/hooks/no_such_guard.py' is not a file", errors)

    def test_hook_file_not_run_by_the_settings_fails(self):
        # shell_parse.py is a helper the hooks import, not a hook the settings run.
        errors = self.errors_after("hook `guardrails/hooks/dbt_guard.py`",
                                   "hook `guardrails/hooks/shell_parse.py`")
        self.assertIn("hook 'guardrails/hooks/shell_parse.py' is not run by any hook", errors)

    def test_hook_removed_from_settings_fails(self):
        errors = self.errors_after("/.claude/hooks/dbt_guard.py", "/.claude/hooks/other.py",
                                   rel="guardrails/settings.template.json")
        self.assertIn("hook 'guardrails/hooks/dbt_guard.py' is not run by any hook", errors)

    def test_hook_outside_hooks_folder_fails(self):
        errors = self.errors_after("hook `guardrails/hooks/dbt_guard.py`", "hook `scripts/check_repo.py`")
        self.assertIn("is not a file in guardrails/hooks/", errors)

    def test_hook_path_escaping_hooks_folder_fails(self):
        errors = self.errors_after("hook `guardrails/hooks/dbt_guard.py`",
                                   "hook `guardrails/hooks/../../scripts/check_repo.py`")
        self.assertIn("is not a file in guardrails/hooks/", errors)

    def test_workflow_outside_workflow_folders_fails(self):
        self.tree.write("elsewhere/ci.yml", "jobs:\n  changelog:\n    runs-on: x\n")
        errors = self.errors_after("CI `.github/workflows/checks.yml`", "CI `elsewhere/ci.yml`")
        self.assertIn("workflow 'elsewhere/ci.yml' is not a file in", errors)

    def test_unreadable_workflow_is_an_error_not_a_crash(self):
        (self.tree.root / ".github/workflows/checks.yml").write_bytes(b"jobs:\n  \xff\xfe:\n")
        self.assertIn("workflow '.github/workflows/checks.yml' cannot be read",
                      " ".join(check_repo.check(self.tree.root)))

    def test_job_parser_reads_comments_and_quoted_ids(self):
        self.tree.write(".github/workflows/x.yml",
                        "name: x  # comment\njobs:   # all jobs\n  # a comment\n"
                        "  \"quoted\":\n    runs-on: x\n    steps:\n      - run: y\n"
                        "  plain:  # trailing\n    runs-on: x\non:\n  push:\n")
        self.assertEqual(check_repo.workflow_jobs(self.tree.root / ".github/workflows/x.yml"),
                         {"quoted", "plain"})

    def test_malformed_rule_heading_fails(self):
        # local-duckdb is not a PRD 5.7 rule, so only the heading check catches this.
        errors = self.errors_after("### local-duckdb: ", "### Local DuckDB: ")
        self.assertIn("heading '### Local DuckDB: Run dbt on local DuckDB only' is not in the form",
                      errors)

    def test_unreadable_settings_still_checks_the_rules(self):
        self.tree.write("guardrails/settings.template.json", "{not json")
        self.tree.write("standards/dbt.md", self.text.replace(section(self.text, "sqlfluff"), ""))
        errors = " ".join(check_repo.check(self.tree.root))
        self.assertIn("settings.template.json: cannot read permissions.deny", errors)
        self.assertIn("PRD 5.7 rule 'sqlfluff'", errors)

    def test_deleted_hook_file_fails(self):
        (self.tree.root / "guardrails/hooks/dbt_guard.py").unlink()
        self.assertIn("dbt_guard.py' is not a file", " ".join(check_repo.check(self.tree.root)))

    def test_missing_workflow_fails(self):
        errors = self.errors_after("CI `.github/workflows/checks.yml`", "CI `.github/workflows/nope.yml`")
        self.assertIn("workflow '.github/workflows/nope.yml' is not a file in", errors)

    def test_missing_job_fails(self):
        errors = self.errors_after("job `changelog`", "job `changelog-check`")
        self.assertIn("has no job 'changelog-check'", errors)

    def test_job_removed_from_workflow_fails(self):
        errors = self.errors_after("\n  changelog:\n", "\n  changelog-renamed:\n",
                                   rel=".github/workflows/checks.yml")
        self.assertIn("has no job 'changelog'", errors)

    def test_step_name_is_not_a_job(self):
        # `with:` and `run:` are keys inside a job, not jobs.
        errors = self.errors_after("job `changelog`", "job `with`")
        self.assertIn("has no job 'with'", errors)

    def test_missing_deny_rule_fails(self):
        errors = self.errors_after('"Bash(snowsql *)",', "", rel="guardrails/settings.template.json")
        self.assertIn("deny rule 'Bash(snowsql *)' is not in", errors)

    def test_missing_sources_fails(self):
        old = section(self.text, "sqlfluff")
        new = old.replace("**Sources:** lds.datapoints", "**Sources:**")
        self.assertIn("rule 'sqlfluff' has no '**Sources:**'", self.errors_after(old, new))

    def test_unknown_source_repo_fails(self):
        old = section(self.text, "sqlfluff")
        new = old.replace("**Sources:** lds.datapoints", "**Sources:** lds.datapoint")
        self.assertIn("unknown source repo 'lds.datapoint'", self.errors_after(old, new))

    def test_duplicate_rule_fails(self):
        dup = section(self.text, "sqlfluff")
        self.assertIn("rule 'sqlfluff' appears more than once", self.errors_after(dup, dup + dup))

    def test_code_block_does_not_end_a_rule(self):
        # no-usage-stats has a YAML block with a `# comment` line before its fields.
        self.assertIn("```yaml\n# dbt_project.yml", section(self.text, "no-usage-stats"))
        self.assertEqual(check_repo.check(self.tree.root), [])


class GuidanceTests(unittest.TestCase):
    """The `## Guidance` chapter of standards/dbt.md: items with no enforcer, which are not rules."""

    ITEM = "### ansi-sql: Prefer standard ANSI SQL"
    CASES = [
        # (name, old text in the real standards, new text, expected error or None for a pass)
        ("guidance needs no enforcer", "", "", None),
        ("guidance with an enforcer", ITEM, ITEM + "\n\n**Enforced by:** review",
         "guidance 'ansi-sql' names an enforcer or safety tag"),
        ("guidance with a safety tag", ITEM, ITEM + "\n\n**Safety:** yes",
         "guidance 'ansi-sql' names an enforcer or safety tag"),
        ("malformed guidance heading", ITEM, "### Prefer standard ANSI SQL",
         "guidance heading '### Prefer standard ANSI SQL' is not in the form"),
        ("guidance ID used by a rule", ITEM, "### contracts: Prefer standard ANSI SQL",
         "'contracts' appears more than once"),
        ("rule moved under guidance loses its enforcer check", "## Guidance",
         "## Guidance\n\n### contracts: Contracts are law\n\n**Enforced by:** hook `nowhere.py`",
         "guidance 'contracts' names an enforcer"),
        ("a later chapter is rules again", ITEM,
         ITEM + "\n\nText.\n\n## More rules\n\n### orphan: No enforcer\n\nText.",
         "rule 'orphan' has no '**Enforced by:**' line"),
    ]

    def test_cases(self):
        for name, old, new, expected in self.CASES:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                tree = RepoTree(Path(tmp))
                text = tree.read("standards/dbt.md")
                self.assertIn(old, text)
                tree.write("standards/dbt.md", text.replace(old, new, 1) if old else text)
                errors = " ".join(check_repo.check(tree.root))
                if expected is None:
                    self.assertEqual(errors, "")
                else:
                    self.assertIn(expected, errors)

    def test_removing_an_enforcer_from_a_rule_still_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = RepoTree(Path(tmp))
            text = tree.read("standards/dbt.md")
            rule = section(text, "macro-expressions")
            tree.write("standards/dbt.md", text.replace(
                rule, rule.replace("**Enforced by:** review\n", ""), 1))
            self.assertIn("rule 'macro-expressions' has no '**Enforced by:**' line",
                          " ".join(check_repo.check(tree.root)))


GOOD_VARIANT = """# example variant

Adds to [the dbt standards](../dbt.md) for one repo.

### extends contracts: Contracts are also documented

Each contract has a page.

**Enforced by:** review
**Sources:** lds.datapoints

### new-rule: A rule the base does not have

Something stricter.

**Enforced by:** review
**Sources:** lds.core.engine
"""
VARIANT = "standards/variants/example.md"
NEW_RULE = "### new-rule: A rule the base does not have"


class VariantTests(unittest.TestCase):
    """standards/variants/: each case changes a good variant, and the check passes or names the problem."""

    CASES = [
        # (name, old text in GOOD_VARIANT, new text, expected error or None for a pass)
        ("good variant passes", "", "", None),
        ("link with an anchor passes", "](../dbt.md)", "](../dbt.md#rules)", None),
        ("no link to the base", "](../dbt.md)", "](dbt.md)", "must link to the base standards"),
        ("link to the wrong file", "](../dbt.md)", "](../other.md)", "must link to the base standards"),
        ("extends an unknown rule", "### extends contracts:", "### extends contract:",
         "extends 'contract', which is not a rule"),
        ("restates a base rule", "### extends contracts:", "### contracts:",
         "restates base rule 'contracts'"),
        ("extends a safety rule", "### extends contracts:", "### extends local-duckdb:",
         "names safety rule 'local-duckdb'"),
        ("restates a safety rule", "### extends contracts:", "### synthetic-data:",
         "names safety rule 'synthetic-data'"),
        ("names a safety rule in prose", "Each contract has a page.",
         "See no-usage-stats for why.", "names safety rule 'no-usage-stats'"),
        ("names a safety rule in a link", "](../dbt.md)", "](../dbt.md#local-duckdb-run-dbt-on-local-duckdb-only)",
         "names safety rule 'local-duckdb'"),
        ("names a safety rule in code", "Something stricter.",
         "Something stricter.\n\n```\nsynthetic-data\n```", "names safety rule 'synthetic-data'"),
        ("names a safety rule in other capitals", "Each contract has a page.",
         "Local-DuckDB is narrower here.", "names safety rule 'local-duckdb'"),
        ("names a safety rule with underscores", "Each contract has a page.",
         "See no_usage_stats.", "names safety rule 'no-usage-stats'"),
        ("names a safety rule in a capitalised anchor", "](../dbt.md)",
         "](../dbt.md#Synthetic-Data-Synthetic-data-only)", "names safety rule 'synthetic-data'"),
        ("a longer ID that contains a safety ID is not a match", NEW_RULE,
         "### local-duckdb-files: A rule the base does not have", None),
        ("## heading defines a base rule", NEW_RULE, "## contracts: Again",
         "defines base rule 'contracts' outside a '###' heading"),
        ("# heading defines a base rule", NEW_RULE, "# extends contracts: Again",
         "defines base rule 'contracts' outside a '###' heading"),
        ("#### heading defines a base rule", NEW_RULE, "#### extends test-first: Again",
         "defines base rule 'test-first' outside a '###' heading"),
        ("###### heading defines a base rule", NEW_RULE, "###### sqlfluff",
         "defines base rule 'sqlfluff' outside a '###' heading"),
        ("bold defines a base rule", "Something stricter.", "**contracts:** Something stricter.",
         "defines base rule 'contracts' outside a '###' heading"),
        ("bold with the colon outside", "Something stricter.", "**extends test-first**: Seeds first.",
         "defines base rule 'test-first' outside a '###' heading"),
        ("bold in other capitals and underscores", "Something stricter.", "**Generated_Files:** Hands off.",
         "defines base rule 'generated-files' outside a '###' heading"),
        ("bold with code around the ID", "Something stricter.", "**`yes-no-names`:** Flags.",
         "defines base rule 'yes-no-names' outside a '###' heading"),
        ("underscore bold defines a base rule", "Something stricter.", "__contracts:__ Again.",
         "defines base rule 'contracts' outside a '###' heading"),
        ("## heading that is not a rule ID passes", NEW_RULE, "## Rules\n\n" + NEW_RULE, None),
        ("#### heading with a new ID passes", "**Sources:** lds.core.engine\n",
         "**Sources:** lds.core.engine\n\n#### note: An aside\n\nText.\n", None),
        ("bold that names a rule in a sentence passes", "Something stricter.",
         "**Contracts are law** still holds.", None),
        ("bold base ID in code is not prose", "Something stricter.",
         "Something stricter.\n\n```\n**contracts:** x\n```", None),
        # Known limits, left to review (see CONTRIBUTING).
        ("known limit: a new ID that starts with a safety ID passes", NEW_RULE,
         "### local-duckdb-ci: A rule the base does not have", None),
        ("known limit: a reworded ID passes", NEW_RULE, "### localduckdb: A rule the base does not have", None),
        ("malformed heading", NEW_RULE, "### New rule: A rule", "is not in the form"),
        ("duplicate rule", NEW_RULE, "### extends contracts: Again", "rule 'contracts' appears more than once"),
        ("no enforcer", "Something stricter.\n\n**Enforced by:** review", "Something stricter.\n\n",
         "rule 'new-rule' has no '**Enforced by:**'"),
        ("enforcer that does not exist", "Something stricter.\n\n**Enforced by:** review",
         "Something stricter.\n\n**Enforced by:** hook `guardrails/hooks/nope.py`",
         "hook 'guardrails/hooks/nope.py' is not a file"),
        ("no sources", "**Sources:** lds.core.engine", "**Sources:**",
         "rule 'new-rule' has no '**Sources:**'"),
        ("unknown source", "**Sources:** lds.core.engine", "**Sources:** lds.engine",
         "unknown source repo 'lds.engine'"),
        ("too long", "Something stricter.", "Something stricter. " + "word " * 500, "keep a variant under"),
    ]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tree = RepoTree(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_cases(self):
        for name, old, new, expected in self.CASES:
            with self.subTest(name):
                self.assertIn(old, GOOD_VARIANT, "the case must change something")
                self.tree.write(VARIANT, GOOD_VARIANT.replace(old, new, 1) if old else GOOD_VARIANT)
                errors = " ".join(check_repo.check(self.tree.root))
                if expected is None:
                    self.assertEqual(errors, "")
                else:
                    self.assertIn(expected, errors)

    def test_real_variants_pass(self):
        self.assertTrue(sorted((REPO / "standards/variants").glob("*.md")))
        self.assertEqual(check_repo.check(REPO), [])

    def test_other_files_in_variants_fail(self):
        self.tree.write("standards/variants/notes.txt", "x")
        self.assertIn("holds only variant .md files", " ".join(check_repo.check(self.tree.root)))

    def test_no_variants_folder_passes(self):
        self.assertFalse((self.tree.root / "standards/variants").exists())
        self.assertEqual(check_repo.check(self.tree.root), [])


class SafetyTagTests(unittest.TestCase):
    """standards/dbt.md tags exactly the rules in SAFETY_RULES."""

    CASES = [
        ("untagged safety rule", "**Safety:** yes\n**Enforced by:** review", "**Enforced by:** review",
         "safety rule 'no-usage-stats' must be present and tagged"),
        ("tag on another rule", "**Enforced by:** review\n**Sources:** lds.transform.conformed, lds.datapoints",
         "**Safety:** yes\n**Enforced by:** review\n**Sources:** lds.transform.conformed, lds.datapoints",
         "rule 'contracts' is tagged '**Safety:** yes' but is not in SAFETY_RULES"),
        ("tag value other than yes", "**Safety:** yes\n**Enforced by:** review",
         "**Safety:** no\n**Enforced by:** review", "'**Safety:**' must be 'yes' or left out"),
    ]

    def test_cases(self):
        for name, old, new, expected in self.CASES:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                tree = RepoTree(Path(tmp))
                text = tree.read("standards/dbt.md")
                self.assertIn(old, text)
                tree.write("standards/dbt.md", text.replace(old, new, 1))
                self.assertIn(expected, " ".join(check_repo.check(tree.root)))

    def test_every_safety_rule_is_tagged_in_the_real_standards(self):
        text = (REPO / "standards/dbt.md").read_text(encoding="utf-8")
        for rule in check_repo.SAFETY_RULES:
            self.assertIn("**Safety:** yes", section(text, rule))


class TemplateTests(unittest.TestCase):
    """templates/: each case changes a real template, and the check passes or names the problem."""

    AGENTS = "templates/AGENTS.md"
    CLAUDE = "templates/CLAUDE.md"
    STANDARDS_LINK = "https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md"
    CASES = [
        # (name, template, old text, new text, expected error or None for a pass)
        ("real templates pass", AGENTS, "", "", None),
        ("unknown placeholder", AGENTS, "{{LDS_VARIANT}} variant", "{{LDS_REPO}} variant",
         "unknown placeholder '{{LDS_REPO}}'"),
        ("misspelt placeholder", CLAUDE, "{{LDS_TAG}}/guardrails", "{{LDS_TAG }}/guardrails",
         "unknown placeholder '{{LDS_TAG }}'"),
        ("unclosed placeholder", AGENTS, "{{LDS_TAG}}: begin", "{{LDS_TAG: begin",
         "has an unclosed '{{'"),
        ("link not pinned to the tag", AGENTS, "blob/{{LDS_TAG}}/standards/dbt.md)",
         "blob/main/standards/dbt.md)", "must be pinned"),
        ("link in other capitals, not pinned", AGENTS, STANDARDS_LINK + ")",
         "https://github.com/billwoodnhs/lds.platform.skills/blob/main/standards/dbt.md)",
         "must be pinned"),
        ("raw link, not pinned", AGENTS, STANDARDS_LINK + ")",
         "https://raw.githubusercontent.com/BillWoodNHS/lds.platform.skills/main/standards/dbt.md)",
         "must be pinned"),
        ("relative link", AGENTS, "](" + STANDARDS_LINK + ")", "](../standards/dbt.md)",
         "link '../standards/dbt.md' must be a full https:// URL"),
        ("placeholder without its braces", AGENTS, "The {{LDS_VARIANT}} variant",
         "The {LDS_VARIANT} variant", "'LDS_VARIANT' must be written '{{LDS_VARIANT}}'"),
        ("link path with a wildcard", AGENTS, STANDARDS_LINK + ")",
         STANDARDS_LINK.replace("dbt.md", "*.md") + ")", "has a path that cannot be checked"),
        ("link path that is absolute", AGENTS, STANDARDS_LINK + ")",
         STANDARDS_LINK.replace("/standards/dbt.md", "//standards/dbt.md") + ")",
         "has a path that cannot be checked"),
        ("link to a missing file", CLAUDE, "guardrails/README.md", "guardrails/READ_ME.md",
         "points to 'guardrails/READ_ME.md', which is not in this repo"),
        ("link to a missing heading", AGENTS, "#test-first-a-failing-test-comes-first",
         "#test-first-tests-first", "'#test-first-tests-first' is not a heading in standards/dbt.md"),
        ("variant link that matches no variant", AGENTS, "variants/{{LDS_VARIANT}}.md",
         "variant/{{LDS_VARIANT}}.md", "which is not in this repo"),
        ("safety rule not linked", AGENTS,
         STANDARDS_LINK + "#no-usage-stats-dbt-sends-no-usage-statistics)", STANDARDS_LINK + ")",
         "must link to safety rule 'no-usage-stats'"),
        ("CLAUDE.md that does not import AGENTS.md", CLAUDE, "@AGENTS.md", "See AGENTS.md.",
         "must start with '@AGENTS.md'"),
    ]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tree = RepoTree(Path(self._tmp.name))
        for rel in (self.AGENTS, self.CLAUDE, "guardrails/README.md",
                    "standards/variants/lds.core.engine.md"):
            self.tree.write(rel, (REPO / rel).read_text(encoding="utf-8"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_cases(self):
        for name, rel, old, new, expected in self.CASES:
            with self.subTest(name):
                text = (REPO / rel).read_text(encoding="utf-8")
                self.assertIn(old, text, "the case must change something")
                self.tree.write(self.AGENTS, (REPO / self.AGENTS).read_text(encoding="utf-8"))
                self.tree.write(self.CLAUDE, (REPO / self.CLAUDE).read_text(encoding="utf-8"))
                self.tree.write(rel, text.replace(old, new, 1) if old else text)
                errors = " ".join(check_repo.check(self.tree.root))
                if expected is None:
                    self.assertEqual(errors, "")
                else:
                    self.assertIn(expected, errors)

    def test_variant_link_needs_a_variant(self):
        (self.tree.root / "standards/variants/lds.core.engine.md").unlink()
        self.assertIn("which is not in this repo", " ".join(check_repo.check(self.tree.root)))

    def test_missing_template_fails(self):
        (self.tree.root / self.CLAUDE).unlink()
        self.assertIn("templates/CLAUDE.md: cannot read", " ".join(check_repo.check(self.tree.root)))

    def test_heading_anchors_follow_github(self):
        self.assertEqual(check_repo.heading_anchors(
            "### yes-no-names: Yes/no columns are named `is_` or `has_`\n"),
            {"yes-no-names-yesno-columns-are-named-is_-or-has_"})

    def test_rendered_templates_have_no_placeholders_left(self):
        for rel in (self.AGENTS, self.CLAUDE):
            text = (REPO / rel).read_text(encoding="utf-8")
            rendered = text.replace("{{LDS_TAG}}", "v0.1.0").replace("{{LDS_VARIANT}}", "lds.core.engine")
            self.assertNotIn("{{", rendered)
            self.assertNotIn("}}", rendered)


if __name__ == "__main__":
    unittest.main()
