# Synthetic dbt fixture

A minimal dbt project for testing this repository's hooks and skills: one synthetic seed, one model, an expected-output seed and a singular test that compares them. It follows the pattern LDS repos already use (`seeds/expected/` plus a `*_matches_expected.sql` test).

- **Local DuckDB only.** `profiles.yml` has a single `dev` target, and it is DuckDB. There is no Snowflake target.
- **Synthetic data only.** Identifiers are made up (`SYN-PAT-…`, `OBS-…`). SNOMED codes are public concept ids chosen at random.
- dbt's anonymous usage statistics are off.

Run it:

```bash
pip install -r requirements.txt
dbt build --profiles-dir . --project-dir .
```

CI builds it on every PR, then removes the model's `where not is_deleted` filter and checks that the build fails.
