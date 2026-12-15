"""Tests for guardrails/hooks/dbt_guard.py. Run with: python -m unittest discover -s tests"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "guardrails" / "hooks" / "dbt_guard.py"
FIXTURE = REPO / "tests" / "fixtures" / "dbt_project"
sys.path.insert(0, str(HOOK.parent))
import dbt_guard  # noqa: E402

PROJECT = "name: demo\nconfig-version: 2\nprofile: demo  # the profile below\n"

# Mirrors patterns in real LDS repos: a DuckDB dev target, a DuckDB target not
# on the allow-list, Snowflake targets, and a YAML anchor shared by several
# Snowflake targets (as in lds.data-ingestion). All names are made up.
PROFILES = """\
demo:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "{{ env_var('DEMO_DUCKDB_PATH', 'target/dev.duckdb') }}"
    scratch:
      type: duckdb
      path: target/scratch.duckdb
    prod:
      type: snowflake
      account: "{{ env_var('SNOWFLAKE_ACCOUNT') }}"
      role: EXAMPLE_ROLE
    sf_dev: &snowflake
      type: snowflake
      account: "{{ env_var('SNOWFLAKE_ACCOUNT') }}"
    uat: *snowflake
"""

# A profile whose `dev` target is really Snowflake: names must not be trusted.
MISLEADING = "demo:\n  target: dev\n  outputs:\n    dev:\n      type: snowflake\n      account: x\n"
JINJA_DEFAULT = "demo:\n  target: \"{{ env_var('DBT_TARGET', 'dev') }}\"\n  outputs:\n    dev:\n      type: duckdb\n"
PROD_DEFAULT = PROFILES.replace("  target: dev", "  target: prod")

BLOCK = [
    "dbt build --target prod",
    "dbt build -t prod",
    "dbt build --target=prod",
    "dbt run --target uat",
    "dbt run --target sf_dev",
    "dbt build --target scratch",
    "dbt build --target missing",
    "dbt --debug build --target prod",
    "DBT_TARGET=prod dbt build",
    "env DBT_TARGET=prod dbt build",
    "dbt build --target dev && dbt build --target prod",
    "python -m dbt build --target prod",
    "python3 -m dbt.cli.main run -t prod",
    "uv run dbt build --target prod",
    "poetry run dbt seed --target prod",
    'bash -c "dbt run --target prod"',
    "echo $(dbt run-operation grant --target prod)",
    "dbt build --target prod 2>&1 | tail -5",
    "dbt show --target prod --inline 'select 1'",
    "dbt debug --target prod",
    "dbt docs generate --target prod",
    "dbt source freshness --target prod",
    "dbt build --project-dir elsewhere",
    "snow sql -q 'select 1'",
    "snowsql -a example -q 'select 1'",
    "/usr/local/bin/snowsql -q 'select 1'",
    "python -c 'import snowflake.connector as sc; sc.connect()'",
    'python3 -c "from snowflake.snowpark import Session"',
    'dbt build --target "prod',
]

ALLOW = [
    "dbt build",
    "dbt build --target dev",
    "dbt build -t dev",
    "dbt build --target=dev --select observation",
    "DBT_TARGET=dev dbt build",
    "python -m dbt build --target dev",
    "uv run dbt test --target dev",
    "dbt deps",
    "dbt clean",
    "dbt parse",
    "dbt ls --resource-type model",
    "dbt list --target prod",
    "dbt docs serve",
    "dbt --version",
    "dbt --help",
    "sqlfluff lint models/",
    "pip install snowflake-connector-python",
    "python -c 'print(1)'",
    "grep -rn 'target prod' docs/",
    "git commit -m 'Explain why dbt build --target prod is blocked'",
    "echo snowflake",
    "",
]


class GuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "home"
        self.project = Path(self._tmp.name) / "project"
        self.project.mkdir()
        (self.home / ".dbt").mkdir(parents=True)
        self.write("dbt_project.yml", PROJECT)
        self.write("profiles.yml", PROFILES)
        self.environ = {"HOME": str(self.home), "USERPROFILE": str(self.home)}

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text, base=None):
        path = (base or self.project) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, command, environ=None):
        return dbt_guard.check_command(command, cwd=str(self.project),
                                       environ={**self.environ, **(environ or {})},
                                       project_root=str(self.project))

    def test_blocked(self):
        for command in BLOCK:
            with self.subTest(command=command):
                self.assertIsNotNone(self.check(command), f"should be blocked: {command!r}")

    def test_allowed(self):
        for command in ALLOW:
            with self.subTest(command=command):
                self.assertIsNone(self.check(command), f"should be allowed: {command!r}: {self.check(command)}")

    def test_target_named_dev_that_is_snowflake_is_blocked(self):
        self.write("profiles.yml", MISLEADING)
        self.assertIn("type 'snowflake'", self.check("dbt build --target dev"))
        self.assertIn("type 'snowflake'", self.check("dbt build"))

    def test_default_target_that_is_not_allowed_is_blocked(self):
        self.write("profiles.yml", PROD_DEFAULT)
        self.assertIsNotNone(self.check("dbt build"))
        self.assertIsNone(self.check("dbt build --target dev"))

    def test_jinja_default_target_needs_explicit_target(self):
        self.write("profiles.yml", JINJA_DEFAULT)
        self.assertIn("--target", self.check("dbt build"))
        self.assertIsNone(self.check("dbt build --target dev"))

    def test_dbt_target_from_environment_is_used(self):
        self.assertIsNotNone(self.check("dbt build", environ={"DBT_TARGET": "prod"}))

    def test_profiles_from_home_dir_when_none_in_project(self):
        (self.project / "profiles.yml").unlink()
        self.assertIn("no profiles.yml", self.check("dbt build"))
        self.write(".dbt/profiles.yml", PROFILES, base=self.home)
        self.assertIsNone(self.check("dbt build --target dev"))
        self.assertIsNotNone(self.check("dbt build --target prod"))

    def test_profiles_dir_flag_and_environment(self):
        self.write("ci/profiles.yml", PROD_DEFAULT)
        self.assertIsNotNone(self.check("dbt build --profiles-dir ci"))
        self.assertIsNotNone(self.check("dbt build", environ={"DBT_PROFILES_DIR": str(self.project / "ci")}))

    def test_cd_into_project_is_followed(self):
        outside = self.project.parent
        reason = dbt_guard.check_command("cd project && dbt build --target dev", cwd=str(outside),
                                         environ=self.environ, project_root=str(self.project))
        self.assertIsNone(reason)
        reason = dbt_guard.check_command("cd project && dbt build --target prod", cwd=str(outside),
                                         environ=self.environ, project_root=str(self.project))
        self.assertIsNotNone(reason)

    def test_allow_list_from_config(self):
        self.write(".claude/lds-guardrails.json", json.dumps({"dbt": {"allowed_targets": ["dev", "scratch"]}}))
        self.assertIsNone(self.check("dbt build --target scratch"))

    def test_config_cannot_allow_snowflake(self):
        self.write(".claude/lds-guardrails.json", json.dumps({"dbt": {"allowed_targets": ["dev", "prod"]}}))
        self.assertIn("type 'snowflake'", self.check("dbt build --target prod"))

    def test_broken_config_blocks(self):
        self.write(".claude/lds-guardrails.json", "{not json")
        self.assertIsNotNone(self.check("dbt build --target dev"))

    def test_yaml_reader(self):
        data = dbt_guard.read_simple_yaml(PROFILES)
        self.assertEqual(data["demo"]["target"], "dev")
        self.assertEqual(data["demo"]["outputs"]["prod"]["type"], "snowflake")
        self.assertEqual(data["demo"]["outputs"]["sf_dev"]["type"], "snowflake")
        self.assertEqual(data["demo"]["outputs"]["uat"], "*snowflake")


class FixtureAndHookTests(unittest.TestCase):
    """The real synthetic fixture, and the hook run as Claude Code runs it."""

    def run_hook(self, command, cwd, tool_name="Bash", raw=None):
        payload = raw if raw is not None else json.dumps(
            {"tool_name": tool_name, "tool_input": {"command": command}, "cwd": str(cwd)})
        env = {k: v for k, v in os.environ.items() if not k.startswith("DBT_")}
        env.pop("CLAUDE_PROJECT_DIR", None)
        return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, env=env)

    def test_fixture_build_is_allowed(self):
        self.assertEqual(self.run_hook("dbt build --profiles-dir . --project-dir .", FIXTURE).returncode, 0)

    def test_fixture_build_from_repo_root_is_allowed(self):
        command = "cd tests/fixtures/dbt_project && dbt build --profiles-dir . --project-dir ."
        self.assertEqual(self.run_hook(command, REPO).returncode, 0)

    def test_fixture_prod_target_is_blocked(self):
        result = self.run_hook("dbt build --profiles-dir . --target prod", FIXTURE)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Blocked by LDS dbt guardrail", result.stderr)

    def test_snowsql_is_blocked(self):
        self.assertEqual(self.run_hook("snowsql -q 'select 1'", FIXTURE).returncode, 2)

    def test_other_tools_are_ignored(self):
        self.assertEqual(self.run_hook("dbt build --target prod", FIXTURE, tool_name="Edit").returncode, 0)

    def test_bad_input_is_blocked(self):
        self.assertEqual(self.run_hook(None, FIXTURE, raw="not json").returncode, 2)

    def test_powershell_tool_is_checked(self):
        self.assertEqual(self.run_hook("dbt build --profiles-dir . --target prod", FIXTURE, tool_name="PowerShell").returncode, 2)


if __name__ == "__main__":
    unittest.main()
