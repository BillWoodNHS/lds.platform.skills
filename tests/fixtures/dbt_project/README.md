# Synthetic dbt fixture

A minimal dbt project for testing this repository's hooks, skills and checks: one synthetic seed, one model, one macro, an expected-output seed and a singular test that compares them. It follows the pattern LDS repos already use (`seeds/expected/` plus a `*_matches_expected.sql` test).

- **Local DuckDB only.** `profiles.yml` has a single `dev` target, and it is DuckDB. There is no Snowflake target.
- **Synthetic data only.** Identifiers are made up (`SYN-PAT-…`, `OBS-…`). SNOMED codes are public concept ids chosen at random.
- dbt's anonymous usage statistics are off.
- It follows the scripted [dbt standards](../../../standards/dbt.md): engine-specific SQL is in the dispatched `as_date` macro, which returns an expression for the model to alias; the models' database comes from a var; and `env.example` lists the one environment variable the project reads. CI checks this with `python scripts/check_dbt_project.py tests/fixtures/dbt_project`.

Run it:

```bash
pip install -r requirements.txt
dbt build --profiles-dir . --project-dir .
```

CI builds it on every PR, then removes the model's `where not is_deleted` filter and checks that the build fails.
