# dbt standards

The rules that LDS dbt repos share, for people and agents alike. Each rule says what enforces it: a hook, a CI check, a deny rule in the settings template, or **review** where nothing can yet. Each cites the LDS repos it comes from. A repo's own `AGENTS.md` or `CLAUDE.md` holds detail that belongs to that repo only.

Variants for a single repo, in [`variants/`](variants/), may add to these rules, never relax them. Rules marked **Safety: yes** keep real data and accounts out of reach, and a variant may not touch them at all: it does not extend, restate or name them.

Many rules are enforced only by **review** in consuming repos, because those repos do not yet run CI for them. That is accepted for v0.1.0; [issue #43](https://github.com/BillWoodNHS/lds.platform.skills/issues/43) tracks adding the CI. Where a rule names a CI job, it is a job in this repository or a workflow template that consuming repos copy.

CI checks that every rule from [PRD 5.7](../docs/requirements/PRD.md#57-standards) is here and that every enforcer named exists (`scripts/check_repo.py`). The format is in [CONTRIBUTING.md](../CONTRIBUTING.md#changing-the-dbt-standards).

## Rules

### test-first: A failing test comes first

Before changing a model, write a worked example: a synthetic input seed, the expected output (`seeds/expected/`), and a singular test or dbt unit test that compares them. Run it and see it fail, then change the model until it passes. Fix a bug the same way.

**Enforced by:** review
**Sources:** lds.core.engine, lds.transform.conformed, lds.datapoints, lds.reference

### no-invented-values: Never invent values

When a value or rule is not decided (a threshold, a code list, a supplier column name), do not guess. Use a placeholder behind configuration (for example a `vars:` entry), list it in `docs/placeholders.md` with who confirms it, and record the question in `docs/open-questions.md`. Supplier column names come from the supplier's documentation or file headers.

**Enforced by:** review
**Sources:** lds.core.engine, lds.data-ingestion, lds.transform.conformed, lds.datapoints, lds.reference

### synthetic-data: Synthetic data only

Seeds, fixtures, examples and documentation use made-up data only: no real or pseudonymised patient-level data, no data from a share, no credentials and no real account names. Account-specific names come from environment variables or environment files, never committed code.

**Safety:** yes
**Enforced by:** hook `guardrails/hooks/dbt_guard.py`; deny `Read(~/.snowflake/**)`; CI `guardrails/workflows/secrets-scan.yml` job `gitleaks`; CI `.github/workflows/secrets-scan.yml` job `gitleaks`; review
**Sources:** lds.core.engine, lds.transform.conformed, lds.datapoints, lds.reference

The hook and deny rule keep agents away from real data, and gitleaks catches credentials (the template workflow for consuming repos, and this repo's own copy). Nothing yet scans for patient identifiers, so review covers the rest.

### local-duckdb: Run dbt on local DuckDB only

Build and test on a local DuckDB target with synthetic data. Agents do not run anything against a Snowflake account, in any environment, even when asked ([PRD 5.2](../docs/requirements/PRD.md#52-access-to-snowflake-and-patient-level-data)). Snowflake builds happen only in CI under a dedicated role.

**Safety:** yes
**Enforced by:** hook `guardrails/hooks/dbt_guard.py`; deny `Bash(snowsql *)`; deny `PowerShell(snowsql *)`; deny `Bash(snow *)`; deny `PowerShell(snow *)`
**Sources:** lds.core.engine, lds.data-ingestion, lds.transform.conformed, lds.datapoints, lds.reference

### contracts: Contracts are law

A model's contract (its enforced dbt contract and any contract document) is what consumers read. Never remove, rename or retype a contracted column without the owner's agreement; add rather than change, and say so in the CHANGELOG.

**Enforced by:** review
**Sources:** lds.transform.conformed, lds.datapoints

Each repo's own CI builds with `contract: {enforced: true}`, which catches a model that no longer matches its contract, but not a contract changed to match.

### yes-no-names: Yes/no columns are named `is_` or `has_`

Name every boolean column as a yes/no question: `is_deleted`, `has_quality_flags`.

**Enforced by:** review
**Sources:** lds.core.engine, lds.reference, lds.datapoints

### changelog-semver: A CHANGELOG entry on every PR, and semver releases

Every consuming repo keeps a `CHANGELOG.md` in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format, and every pull request adds an entry under `[Unreleased]`. Releases are semver git tags (`vX.Y.Z`): major for a change consumers must act on, minor for new behaviour, patch for fixes. A repo that has never released is pre-1.0 (`0.y.z`) until its first tag. A repo without a CHANGELOG (lds.data-ingestion, for example) gets one from `setup-lds-repo` when it adopts these skills.

**Enforced by:** CI `.github/workflows/checks.yml` job `changelog`; review
**Sources:** lds.core.engine, lds.transform.conformed, lds.datapoints, lds.reference

The CI job enforces this in this repo only, and only checks that a PR changes `CHANGELOG.md`; review checks that the entry is under `[Unreleased]`. In consuming repos the enforcer is review until they have CI for it ([#43](https://github.com/BillWoodNHS/lds.platform.skills/issues/43)); lds.datapoints already checks with `make scope`. Review covers the version in every repo.

### sqlfluff: sqlfluff runs where configured

A repo that configures sqlfluff (a `.sqlfluff` file, or sqlfluff in its pre-commit or CI) lints SQL with it before committing and in CI, with its own dialect and rules. A repo that has not adopted sqlfluff does not have to. Only lds.datapoints uses it today.

**Enforced by:** review
**Sources:** lds.datapoints

### generated-files: Never hand-edit generated files

Files a generator writes (they say so in their first line) are changed by changing the generator's input and regenerating. Commit the input and the regenerated files together.

**Enforced by:** review
**Sources:** lds.core.engine, lds.data-ingestion, lds.datapoints, lds.reference

### no-usage-stats: dbt sends no usage statistics

dbt sends anonymous usage statistics to an outside host unless told not to. Turn them off in every dbt project:

```yaml
# dbt_project.yml
flags:
  send_anonymous_usage_stats: false
```

In CI, also set `DBT_SEND_ANONYMOUS_USAGE_STATS: "false"`.

**Safety:** yes
**Enforced by:** review
**Sources:** lds.core.engine, lds.reference

### engine-neutral-models: Engine-specific SQL lives in macros

Agents test models on local DuckDB and production runs on Snowflake ([PRD 5.6](../docs/requirements/PRD.md#56-testing-approach-for-dbt)), so a model holds no SQL that differs between engines: no branching on `target.type`, `target.name` or `adapter.type()`. Put it in a macro, with [`adapter.dispatch`](https://docs.getdbt.com/reference/dbt-jinja-functions/dispatch) and one implementation per adapter (`default__`, `snowflake__`) where behaviour differs. The synthetic fixture's `as_date` macro is an example.

A model may keep engine-specific SQL only with an exception comment that points to a GitHub issue promising the fix:

```sql
-- lds-exception: engine-neutral-models #123 Snowflake-only function until the macro lands
```

The comment can also be Jinja (`{# lds-exception: ... #}`), and opens on the same line as `lds-exception:`. It needs the rule ID, an issue (`#123` in the same repo, or `owner/repo#123`) and a reason, in that order. Search for `lds-exception` to find every one. A comment in any other form, or one in a model with no engine-specific SQL, fails the check.

**Enforced by:** CI `.github/workflows/checks.yml` job `dbt-standards`; review
**Sources:** lds.datapoints, lds.transform.conformed, lds.core.engine

The CI job runs [`scripts/check_dbt_project.py`](../scripts/check_dbt_project.py) on this repo's synthetic fixture. Consuming repos rely on review until they run the same script in CI ([#43](https://github.com/BillWoodNHS/lds.platform.skills/issues/43)). `setup-lds-repo` copies the script into a consuming repo, pinned to the release tag, as it does the hooks. Run it as `python check_dbt_project.py [--exclude GLOB ...] [path ...]`; `--exclude` (repeatable) skips projects whose folder matches the glob, relative to the path given, such as synthetic test fixture projects (`--exclude 'tests/fixtures/*'`). The script reads the Jinja in model files under `model-paths` only, including Jinja inside SQL `--` comments, which dbt still renders; macros may branch on the target.

Known limits, left to review: the exception is a one-line comment, so `lds-exception:` on an inner line of a multi-line comment fails as malformed; and branching on the target through a variable that holds the engine type is not caught.

### no-database-names: No database or warehouse names in model configs

Model configs do not name a target database or warehouse (`database`, a snapshot's `target_database`, `snowflake_warehouse`), either as a literal or through a conditional on the target. They use a variable, or a macro that reads one, so each name is written in one place: the `vars:` block in `dbt_project.yml`, or the repo's environment files (for example `environments/<env>.yml` in lds.core.engine). dbt does not load a separate vars file by itself: a repo that keeps one passes it with `--vars` and says how in its `CLAUDE.md`. `dbt_project.yml` cannot read its own `vars:` block, so a config set there gives its default in the call: `+database: "{{ var('raw_database', target.database) }}"`.

**Enforced by:** CI `.github/workflows/checks.yml` job `dbt-standards`; review
**Sources:** lds.transform.conformed, lds.core.engine

The script checks `config()` calls in models and snapshots, and the `models:`, `seeds:` and `snapshots:` blocks of `dbt_project.yml` and of YAML files under the model, seed and snapshot paths. Source definitions are not model configs and are not checked. Known limits, left to review: the dict form `config({'database': ...})` and flow-style YAML (`config: {database: ...}`) are not caught. As for the rule above, consuming repos rely on review until #43.

### env-example: A committed `env.example` lists the environment variables

Every dbt project commits an `env.example` next to `dbt_project.yml` that lists each environment variable the project reads with `env_var()`: names and comments only (`NAME=`), never values. It is named `env.example`, not `.env.example`, because the settings template denies agents reading `.env` and `.env.*`, and Claude Code cannot allow one file back once a deny rule matches; keeping the deny broad is the safer choice. Make sure `.gitignore` does not ignore it.

**Enforced by:** CI `.github/workflows/checks.yml` job `dbt-standards`; review
**Sources:** lds.datapoints, lds.data-ingestion, lds.transform.conformed, lds.core.engine

The script fails a project with no `env.example`, a line in it that holds a value, or an `env_var()` it does not list. A synthetic test fixture project that needs no `env.example` is skipped with `--exclude`. As for the rules above, consuming repos rely on review until #43.

### macro-expressions: Single-column macros return an expression without an alias

A macro that computes one column returns the expression only; the calling model adds `as column_name`, so macros compose.

**Enforced by:** review
**Sources:** lds.datapoints, lds.transform.conformed

## Guidance

Advice, not rules: nothing enforces these, and a variant cannot extend them.

### ansi-sql: Prefer standard ANSI SQL

Write standard SQL that runs on both DuckDB and Snowflake where you can, and use a macro (see engine-neutral-models above) where you cannot. Prefer `cast(x as type)` to `x::type`, `coalesce` to `nvl` or `ifnull`, and `case` to `iff`.
