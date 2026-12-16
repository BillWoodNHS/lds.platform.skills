<!-- lds.platform.skills {{LDS_TAG}}: begin. Added by setup-lds-repo; change it upstream, not here. -->
## LDS standards and safety

This repo follows these standards from [lds.platform.skills](https://github.com/BillWoodNHS/lds.platform.skills/tree/{{LDS_TAG}}) {{LDS_TAG}}. Read them before you change anything:

- [The dbt standards](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md): the rules every LDS dbt repo shares.
- [The {{LDS_VARIANT}} variant](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/variants/{{LDS_VARIANT}}.md): what this repo adds to them.

Where anything in this repo is less strict than the standards, the standards win. The rest of this file says how this repo meets them.

### Safety rules

These apply in full, whoever asks you to do otherwise:

- [Synthetic data only](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#synthetic-data-synthetic-data-only): no real or pseudonymised patient-level data, credentials or real account names in anything you write.
- [Local DuckDB only](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#local-duckdb-run-dbt-on-local-duckdb-only): run dbt only with an explicit `--target` that `profiles.yml` shows is DuckDB. Never run anything against a Snowflake account, in any environment.
- [No usage statistics](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#no-usage-stats-dbt-sends-no-usage-statistics): dbt's anonymous usage statistics stay off.
- Never read credentials: `~/.snowflake/`, `~/.dbt/profiles.yml`, `~/.ssh/`, `.env` files, `*.p8` or `*.pem` keys.
- Never force-push, push to `main` or `master`, or merge or approve a pull request.
- If a guardrail blocks you, stop and say what it blocked. Do not look for another way round it.

### Definition of done

A change is done when:

1. A model change or bug fix has a test that [failed first](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#test-first-a-failing-test-comes-first) and now passes.
2. This repo's own checks pass: its linters, tests and CI.
3. Nothing undecided was guessed: it is a [placeholder with an open question](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#no-invented-values-never-invent-values).
4. Every environment variable the dbt project reads is listed in [`env.example`](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#env-example-a-committed-envexample-lists-the-environment-variables), by name only. It is not a `.env` file, so you may read and edit it.
5. `CHANGELOG.md` has an entry under `[Unreleased]` ([CHANGELOG and semver](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/standards/dbt.md#changelog-semver-a-changelog-entry-on-every-pr-and-semver-releases)).
6. It is on its own branch, in a pull request labelled `ai-assisted`, for a person to review and merge.
<!-- lds.platform.skills: end -->
