# lds.core.engine variant

What differs from [the dbt standards](../dbt.md) for `lds.core.engine` and for `lds.data-ingestion`, which runs the engine as its `engine/` submodule. Every base rule applies in full; this file only adds to them. Where a repo's own `CLAUDE.md` is less strict than the base, the base wins.

Commands, folders and step-by-step detail stay in each repo's `CLAUDE.md`. The rules below say what is required; the `CLAUDE.md` files say how.

## Rules

### extends test-first: Engine code is tested with pytest and synthetic fixture projects

In lds.core.engine the code under test is the Python generator. The failing test is a pytest test. When it checks generated SQL or dbt models, it uses a synthetic fixture project under `tests/fixtures/` (its own `lds_engine.yml` and dataset manifests) and runs the generated models on local DuckDB.

**Enforced by:** review
**Sources:** lds.core.engine

### extends no-invented-values: Undecided values are TBC placeholders in the engine's configuration

The configuration that holds an undecided value is `lds_engine.yml` for engine settings and the environment files for platform names. A placeholder is marked so one search finds them all: `TBC_…`, or `tbc…` where a name allows only lower-case letters and digits.

**Enforced by:** review
**Sources:** lds.core.engine, lds.data-ingestion

### extends generated-files: lds-engine output is generated, and the generator is input

A file whose first line is a comment starting `lds-engine: generated` (`--` in SQL, `#` in YAML) is generated. Its input is the dataset manifests and `lds_engine.yml`; in lds.core.engine the generator's own code is input too, so its committed example output is regenerated with any change to it.

**Enforced by:** review
**Sources:** lds.core.engine, lds.data-ingestion

lds.core.engine's snapshot tests and lds.data-ingestion's `lds-engine check` catch output that does not match its input, in those repos' own CI.

### extends no-database-names: Platform names live only in the engine's environment files

Account, warehouse, storage, integration and role names are written only in lds.core.engine's `environments/<env>.yml`; lds.data-ingestion reads the same files through its submodule. Templates and committed generated output refer to them by placeholder, filled in at build time. A real name is written there only once it has been given; an agent never invents one, and keeps the placeholder, marked as above, until then.

**Enforced by:** review
**Sources:** lds.core.engine, lds.data-ingestion

### coverage-floor: Python test coverage never falls below the floor

lds.core.engine's Python code keeps test coverage at or above `fail_under` in `pyproject.toml`. Raise the floor as coverage grows. A pull request never lowers it, and never leaves code out of coverage measurement to stay above it.

**Enforced by:** review
**Sources:** lds.core.engine

The engine's own CI fails a run below the floor; review catches a lowered floor.
