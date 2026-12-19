---
name: dbt-tdd
description: "Change a dbt model test-first on local DuckDB: synthetic input and expected-output seeds, a test comparing them that fails first, then the model change. Use when adding or changing a column, filter or rule in a dbt model, or fixing a bug in one. Do not use when no dbt model changes, for engine or other Python code (use pytest), or for behaviour only Snowflake can show."
---

One behaviour per cycle, test first.

## Before you start

1. **Follow the standards** the repo's `AGENTS.md` links to (the LDS dbt standards and the repo's variant). If it links to none, tell the user to run `setup-lds-repo`, then carry on.
2. **Pick the target** (rule `local-duckdb`): one on the allow-list in `.claude/lds-guardrails.json` (`dev` if that file is missing) that the project's own `profiles.yml` shows is `type: duckdb`. Pass it as `--target` every time. If there is none, or the profile is only in `~/.dbt/` (never read it), stop and ask the user. Never try another target.
3. **State the rule** in one sentence. If a value is undecided, never guess: follow rule `no-invented-values` (a `vars:` placeholder, `docs/placeholders.md`, `docs/open-questions.md`).

## Red

4. **Write the synthetic input** seed (rule `synthetic-data`): made-up identifiers only. Include rows on and each side of every boundary, and nulls.
5. **Write the expected output** seed in `seeds/expected/`, worked out by hand, never by running the model.
6. **Write the test** (rule `test-first`): a singular test returning any row the model and expected seed do not share, and one when their row counts differ (`except` ignores duplicates), or a dbt unit test. Extend an existing one.
7. **See it fail.** From the dbt project's folder, run `dbt build --target <target> --select +<test>` (for a unit test, `+<model>`), adding `--full-refresh` if a seed's columns changed. Check it fails for the expected reason (a missing column, wrong rows), not a typo or unloaded seed. Show the user.

## Green

8. **Change the model**, no more than the test needs. No branching on the target: engine-specific SQL goes in a dispatched macro or a cross-database one such as `dbt.dateadd` (rule `engine-neutral-models`). No database or warehouse names in configs (rule `no-database-names`). List any new `env_var()` in `env.example` (rule `env-example`).
9. **See it pass** with the same command; show the user. Then run `dbt build --target <target> --select <model>+`.
10. **Run sqlfluff** on the changed files, from the same folder, if the repo configures it (rule `sqlfluff`). With the `dbt` templater, only if its config sets your DuckDB `target`, no other `profile`, and `profiles_dir` to the folder whose `profiles.yml` you checked; otherwise tell the user and skip it.
11. **Repeat** from step 4 for the next behaviour.

## When not to use it

- **No dbt model changes.**
- **Engine or other Python code:** use pytest (see the lds.core.engine variant).
- **Behaviour only Snowflake shows** (a Snowflake-only function, grants, a share): stop and tell the user what cannot be tested locally. Never point anything at another target.
