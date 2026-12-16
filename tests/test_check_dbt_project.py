"""Tests for scripts/check_dbt_project.py. Run with: python -m unittest discover -s tests"""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import check_dbt_project  # noqa: E402

PROJECT_YML = """name: p
profile: p
model-paths: ["models"]
models:
  p:
    +materialized: view
"""
MODEL = """select
    {{ as_date('clinical_date') }} as clinical_date
from {{ ref('seed') }}
"""
ENV_EXAMPLE = "# Names only.\nLDS_PATH=\n"
PROFILES = "p:\n  outputs:\n    dev:\n      path: \"{{ env_var('LDS_PATH', 'x.duckdb') }}\"\n"
GOOD = {
    "dbt_project.yml": PROJECT_YML,
    "profiles.yml": PROFILES,
    "env.example": ENV_EXAMPLE,
    "models/observation.sql": MODEL,
    "macros/as_date.sql": "{% macro as_date(c) %}{{ return(adapter.dispatch('as_date')(c)) }}"
                          "{% endmacro %}{# target.type is fine in a macro #}",
}
BRANCH = "{% if target.type == 'snowflake' %}to_date(x){% else %}cast(x as date){% endif %}"

# (name, file, new content or None to delete it, expected error or None for a pass)
CASES = [
    ("good project passes", None, None, None),

    # engine-neutral-models
    ("target.type in a model", "models/observation.sql", f"select {BRANCH} as d",
     "engine-specific SQL ('target.type')"),
    ("target.name in a model", "models/observation.sql",
     "select 1 {% if target.name == 'prod' %}where 1=1{% endif %}", "('target.name')"),
    ("target['type'] in a model", "models/observation.sql",
     "select '{{ target['type'] }}' as t", "engine-specific SQL"),
    ("adapter.type() in a model", "models/observation.sql",
     "select '{{ adapter.type() }}' as t", "engine-specific SQL"),
    ("spacing does not hide it", "models/observation.sql",
     "select {% if target . type == 'duckdb' %}1{% endif %} as t", "engine-specific SQL"),
    ("nested model folder", "models/a/b/m.sql", f"select {BRANCH} as d", "models/a/b/m.sql"),
    ("mention in a SQL comment passes", "models/observation.sql",
     "-- target.type is not used here\nselect 1 as x", None),
    ("mention in a Jinja comment passes", "models/observation.sql",
     "{# target.name #}\nselect 1 as x", None),
    ("target.database is not branching", "models/observation.sql",
     "select '{{ target.database }}' as d", None),
    ("target.type in a macro passes", "macros/x.sql",
     "{% macro x() %}" + BRANCH + "{% endmacro %}", None),
    ("target.type in a singular test passes", "tests/t.sql", f"select {BRANCH} as d where false", None),
    ("SQL exception passes", "models/observation.sql",
     f"-- lds-exception: engine-neutral-models #12 Snowflake only until the macro lands\nselect {BRANCH} as d",
     None),
    ("Jinja exception passes", "models/observation.sql",
     f"{{# lds-exception: engine-neutral-models #12 reason #}}\nselect {BRANCH} as d", None),
    ("trimmed Jinja exception passes", "models/observation.sql",
     f"{{#- lds-exception: engine-neutral-models #12 reason -#}}\nselect {BRANCH} as d", None),
    ("cross-repo issue passes", "models/observation.sql",
     f"-- lds-exception: engine-neutral-models BillWoodNHS/lds.datapoints#7 reason\nselect {BRANCH} as d",
     None),
    ("exception without an issue", "models/observation.sql",
     f"-- lds-exception: engine-neutral-models reason only\nselect {BRANCH} as d",
     "malformed lds-exception"),
    ("exception without a reason", "models/observation.sql",
     f"-- lds-exception: engine-neutral-models #12\nselect {BRANCH} as d", "malformed lds-exception"),
    ("exception without a rule", "models/observation.sql",
     f"-- lds-exception: #12 reason\nselect {BRANCH} as d", "malformed lds-exception"),
    ("issue number zero", "models/observation.sql",
     f"-- lds-exception: engine-neutral-models #0 reason\nselect {BRANCH} as d", "malformed lds-exception"),
    ("misspelt exception", "models/observation.sql",
     f"-- LDS-Exception engine-neutral-models #12 reason\nselect {BRANCH} as d", "malformed lds-exception"),
    ("exception for a rule that allows none", "models/observation.sql",
     "-- lds-exception: no-database-names #12 reason\nselect 1 as x", "allows no lds-exception"),
    ("unused exception", "models/observation.sql",
     "-- lds-exception: engine-neutral-models #12 reason\nselect 1 as x", "remove the comment"),

    ("table aliased target is not branching", "models/observation.sql",
     "select t.id from {{ ref('seed') }} as target join y as t on target.name = t.name", None),
    ("Jinja in a SQL comment is still rendered", "models/observation.sql",
     "-- {% if target.type == 'snowflake' %}\nselect 1 as x\n-- {% endif %}", "engine-specific SQL"),
    ("'--' in a string does not hide a branch", "models/observation.sql",
     "select concat(a, '--', b) {% if target.type == 'snowflake' %}, x{% endif %} as y",
     "engine-specific SQL"),

    # no-database-names, in model SQL
    ("literal database in config", "models/observation.sql",
     "{{ config(database='RAW_DB') }}\nselect 1 as x", "config database='RAW_DB'"),
    ("literal warehouse in config", "models/observation.sql",
     "{{ config(materialized='table', snowflake_warehouse=\"WH_X\") }}\nselect 1 as x",
     "snowflake_warehouse=\"WH_X\""),
    ("conditional database in config", "models/observation.sql",
     "{{ config(database=('A' if target.name == 'prod' else target.database)) }}\nselect 1 as x",
     "names a database or warehouse"),
    ("config spread over lines", "models/observation.sql",
     "{{\n  config(\n    alias='x',\n    database = 'RAW_DB'\n  )\n}}\nselect 1 as x", "names a database"),
    ("escaped quote does not hide a later argument", "models/observation.sql",
     "{{ config(alias='it\\'s', database='RAW_DB') }}\nselect 1 as x", "names a database"),
    ("var in config passes", "models/observation.sql",
     "{{ config(database=var('raw_database')) }}\nselect 1 as x", None),
    ("macro returning a var passes", "models/observation.sql",
     "{{ config(alias='x', database=dataset_database('pds')) }}\nselect 1 as x", None),
    ("comma inside a string does not split", "models/observation.sql",
     "{{ config(alias='a,b', database=var('d')) }}\nselect 1 as x", None),
    ("schema is not checked", "models/observation.sql",
     "{{ config(schema='staging') }}\nselect 1 as x", None),
    ("database in plain SQL is not config", "models/observation.sql",
     "select 1 as x where 'database' = 'RAW_DB'", None),

    # no-database-names, in YAML
    ("literal +database in dbt_project.yml", "dbt_project.yml",
     PROJECT_YML + "    +database: RAW_DB\n", "dbt_project.yml:7: database: RAW_DB"),
    ("quoted literal database in dbt_project.yml", "dbt_project.yml",
     PROJECT_YML + "    staging:\n      +database: \"RAW_DB\"\n", "names a database"),
    ("Jinja literal in dbt_project.yml", "dbt_project.yml",
     PROJECT_YML + "    +database: \"{{ 'RAW_DB' }}\"\n", "names a database"),
    ("warehouse branching on target", "dbt_project.yml",
     PROJECT_YML + "    +snowflake_warehouse: \"{{ 'BIG' if target.name == 'prod' else 'SMALL' }}\"\n",
     "snowflake_warehouse"),
    ("seeds block is checked", "dbt_project.yml",
     PROJECT_YML + "seeds:\n  p:\n    +database: RAW_DB\n", "names a database"),
    ("var in dbt_project.yml passes", "dbt_project.yml",
     PROJECT_YML + "    +database: \"{{ var('raw_database', target.database) }}\"  # a comment\n", None),
    ("database in vars block passes", "dbt_project.yml",
     PROJECT_YML + "vars:\n  raw_database: RAW_DB\n", None),
    ("literal database in a model's YAML config", "models/observation.yml",
     "version: 2\nmodels:\n  - name: observation\n    config:\n      database: RAW_DB\n",
     "models/observation.yml:5"),
    ("compact list in model YAML", "models/observation.yml",
     "models:\n- name: observation\n  config:\n    snowflake_warehouse: WH\n", "names a database"),
    ("literal target_database in dbt_project.yml", "dbt_project.yml",
     PROJECT_YML + "snapshots:\n  p:\n    +target_database: RAW_SNAP\n", "target_database"),
    ("literal database in a seed properties file", "seeds/props.yml",
     "seeds:\n  - name: s\n    config:\n      database: RAW_PROD\n", "seeds/props.yml:4"),
    ("literal target_database in a snapshot", "snapshots/s.sql",
     "{% snapshot s %}{{ config(target_database='RAW_SNAP', unique_key='id') }}"
     "select 1 as id{% endsnapshot %}", "snapshots/s.sql: config target_database"),
    ("source database is not a model config", "models/sources.yml",
     "version: 2\nsources:\n  - name: raw\n    database: RAW_DB\n", None),

    # env-example
    ("env.example with a byte order mark", "env.example", "\ufeffLDS_PATH=\n", None),
    ("missing env.example", "env.example", None, "env.example: missing"),
    ("env var not listed", "env.example", "# nothing\n", "does not list LDS_PATH, used in profiles.yml"),
    ("env var in a model not listed", "models/observation.sql",
     "select '{{ env_var(\"LDS_OTHER\") }}' as x", "does not list LDS_OTHER"),
    ("value in env.example", "env.example", "LDS_PATH=/secret/path\n", "never holds values"),
    ("export line in env.example", "env.example", "export LDS_PATH=\n", "never holds values"),
    ("name without = passes", "env.example", "LDS_PATH\n", None),
    ("unused name passes", "env.example", "LDS_PATH=\nLDS_CI_ONLY=\n", None),
    ("env var in build output is ignored", "target/compiled/x.sql",
     "select '{{ env_var(\"LDS_BUILD\") }}'", None),
    ("env var in packages is ignored", "dbt_packages/pkg/macros/x.sql",
     "{{ env_var('LDS_PACKAGE') }}", None),
]


class CheckDbtProjectTests(unittest.TestCase):
    def test_cases(self):
        for name, rel, content, expected in CASES:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for path, text in GOOD.items():
                    (root / path).parent.mkdir(parents=True, exist_ok=True)
                    (root / path).write_text(text, encoding="utf-8")
                if rel and content is None:
                    (root / rel).unlink()
                elif rel:
                    (root / rel).parent.mkdir(parents=True, exist_ok=True)
                    (root / rel).write_text(content, encoding="utf-8")
                errors = " ".join(check_dbt_project.check([root]))
                if expected is None:
                    self.assertEqual(errors, "")
                else:
                    self.assertIn(expected, errors)

    def test_finds_projects_below_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dbt" / "models").mkdir(parents=True)
            (root / "dbt" / "dbt_project.yml").write_text(PROJECT_YML, encoding="utf-8")
            (root / "dbt" / "models" / "m.sql").write_text(
                "select '{{ target.name }}' as t", encoding="utf-8")
            errors = " ".join(check_dbt_project.check([root]))
            self.assertIn("dbt/models/m.sql: engine-specific SQL", errors)
            self.assertIn("dbt/env.example: missing", errors)

    def test_no_project_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("no dbt_project.yml found", " ".join(check_dbt_project.check([Path(tmp)])))

    def test_other_model_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "transform").mkdir()
            (root / "dbt_project.yml").write_text(
                "name: p\nmodel-paths: ['transform']\n", encoding="utf-8")
            (root / "env.example").write_text("", encoding="utf-8")
            (root / "transform" / "m.sql").write_text(
                "select '{{ target.type }}' as t", encoding="utf-8")
            self.assertIn("transform/m.sql", " ".join(check_dbt_project.check([root])))

    def test_block_list_model_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "m").mkdir(parents=True)
            (root / "dbt_project.yml").write_text(
                "name: p\nmodel-paths:\n  - src/m  # models\n", encoding="utf-8")
            (root / "env.example").write_text("", encoding="utf-8")
            (root / "src" / "m" / "x.sql").write_text(
                "select '{{ target.type }}' as t", encoding="utf-8")
            self.assertIn("src/m/x.sql", " ".join(check_dbt_project.check([root])))

    def test_missing_model_path_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dbt_project.yml").write_text(
                "name: p\nmodel-paths: ['nowhere']\n", encoding="utf-8")
            (root / "env.example").write_text("", encoding="utf-8")
            self.assertIn("model path nowhere does not exist",
                          " ".join(check_dbt_project.check([root])))

    def test_nested_project_is_checked_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, text in GOOD.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text, encoding="utf-8")
            nested = root / "integration_tests"
            (nested / "models").mkdir(parents=True)
            (nested / "dbt_project.yml").write_text(PROJECT_YML, encoding="utf-8")
            (nested / "models" / "i.sql").write_text(
                "select '{{ env_var(\"IT_ONLY\") }}' as x", encoding="utf-8")
            errors = check_dbt_project.check([root])
            self.assertEqual(errors, ["integration_tests/env.example: missing; list the "
                                      "project's environment variables in it, names only "
                                      "(env-example)"])

    def test_exclude(self):
        # (name, excludes, projects that should still be reported for a missing env.example)
        cases = [
            ("no exclude checks every project", [], [".", "dbt", "tests/fixtures/a",
                                                     "tests/fixtures/b/deep"]),
            ("one fixture folder", ["tests/fixtures/a"], [".", "dbt", "tests/fixtures/b/deep"]),
            ("star matches across folders", ["tests/fixtures/*"], [".", "dbt"]),
            ("repeatable", ["tests/fixtures/*", "dbt"], ["."]),
            ("trailing slash ignored", ["dbt/"], [".", "tests/fixtures/a",
                                                  "tests/fixtures/b/deep"]),
            ("the root itself", ["."], ["dbt", "tests/fixtures/a", "tests/fixtures/b/deep"]),
            ("no match leaves all", ["fixtures"], [".", "dbt", "tests/fixtures/a",
                                                   "tests/fixtures/b/deep"]),
            ("question mark and classes", ["tests/fixtures/[ab]*"], [".", "dbt"]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in (".", "dbt", "tests/fixtures/a", "tests/fixtures/b/deep"):
                (root / folder / "models").mkdir(parents=True, exist_ok=True)
                (root / folder / "dbt_project.yml").write_text(PROJECT_YML, encoding="utf-8")
            for name, excludes, reported in cases:
                with self.subTest(name):
                    files = [e.split(":")[0] for e in check_dbt_project.check([root], excludes)]
                    self.assertEqual(sorted(files), sorted(
                        "env.example" if p == "." else f"{p}/env.example" for p in reported))

    def test_excluded_project_files_are_not_checked_as_the_outer_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, text in GOOD.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text, encoding="utf-8")
            fixture = root / "tests" / "fixtures" / "f"
            (fixture / "models").mkdir(parents=True)
            (fixture / "dbt_project.yml").write_text(PROJECT_YML, encoding="utf-8")
            (fixture / "models" / "m.sql").write_text(
                "select '{{ env_var(\"FIXTURE_ONLY\") }}', '{{ target.type }}'",
                encoding="utf-8")
            self.assertEqual(check_dbt_project.check([root], ["tests/fixtures/*"]), [])

    def test_main_exclude_option(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            (Path(tmp) / "fx" / "models").mkdir(parents=True)
            (Path(tmp) / "fx" / "dbt_project.yml").write_text(PROJECT_YML, encoding="utf-8")
            self.assertEqual(check_dbt_project.main(["x", tmp]), 1)
            self.assertEqual(check_dbt_project.main(["x", "--exclude", "fx", tmp]), 0)
            self.assertEqual(check_dbt_project.main(["x", tmp, "--exclude", "f*"]), 0)

    def test_synthetic_fixture_passes(self):
        self.assertEqual(check_dbt_project.check([REPO / "tests/fixtures/dbt_project"]), [])

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            self.assertEqual(check_dbt_project.main(["x", str(REPO / "tests/fixtures/dbt_project")]), 0)
            self.assertEqual(check_dbt_project.main(["x", tmp]), 1)


if __name__ == "__main__":
    unittest.main()
