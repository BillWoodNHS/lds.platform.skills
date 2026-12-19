# Synthetic dbt fixture

A minimal dbt project for testing this repository's hooks, skills and checks: one synthetic seed, one model, one macro, an expected-output seed and a singular test that compares them. It follows the pattern LDS repos already use (`seeds/expected/` plus a `*_matches_expected.sql` test).

- **Local DuckDB only.** `profiles.yml` has a single `dev` target, and it is DuckDB. There is no Snowflake target.
- **Synthetic data only.** Identifiers are made up (`SYN-PAT-…`, `OBS-…`). SNOMED codes are public concept ids chosen at random.
- dbt's anonymous usage statistics are off.
- `observation.is_active` follows a made-up rule: the patient has an observation dated in the 12 months up to and including a fixed reference date (`2025-06-30`), so after `2024-06-30` (excluded) and up to `2025-06-30` (included): exactly 12 months. Both values are vars in `dbt_project.yml`. It was added test-first with the `dbt-tdd` skill, and its synthetic rows sit on and just either side of each edge of the window (`2024-06-29`, `2024-06-30`, `2024-07-01`, `2025-06-30`, `2025-07-01`). They also cover a patient with no dated observation, a deleted observation that must not count, and older and undated rows of an active patient, which are active too.
- `observation_matches_expected` compares the model with the expected seed both ways with `except`, and also checks that the row counts match, because `except` ignores duplicate rows.
- It follows the scripted [dbt standards](../../../standards/dbt.md): engine-specific SQL is in the dispatched `as_date` macro, which returns an expression for the model to alias; the models' database comes from a var; and `env.example` lists the one environment variable the project reads. CI checks this with `python scripts/check_dbt_project.py tests/fixtures/dbt_project`.

Run it:

```bash
pip install -r requirements.txt
dbt build --profiles-dir . --project-dir .
```

CI builds it on every PR, then removes the model's `where not is_deleted` filter and checks that the build fails.
