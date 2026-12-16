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
