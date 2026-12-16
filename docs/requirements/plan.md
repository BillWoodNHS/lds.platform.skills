# Plan: v0.1.0

Small, independently reviewable tasks, ordered by dependency. Each is one PR on its own `claude/<nn>-<topic>` branch from `main`, with a CHANGELOG entry. Once approved, each task becomes a GitHub issue in this repo, labelled `v0.1.0` plus `core`, `data-engineering` or `guardrails`.

| # | Task | Depends on |
| --- | --- | --- |
| 1 | Requirements: grill-me, grilling, SOURCES, PRD, plan | — |
| 2 | Skeleton and repo CI | 1 |
| 3 | Synthetic dbt fixture | 2 |
| 4 | Git guardrail hook | 2 |
| 5 | dbt-target and Snowflake hook | 3, 4 |
| 6 | Settings template, sandbox and gitleaks | 4, 5 |
| 7 | Dogfood: this repo under its own guardrails | 6 |
| 8 | `standards/dbt.md` | 2 |
| 8b | More dbt standards: engine-neutral models, no database names, `env.example`, ANSI guidance | 8 |
| 9 | `lds.core.engine` standards variant | 8 |
| 10 | `AGENTS.md` and `CLAUDE.md` templates | 8 |
| 11 | `to-spec` (adapted) | 2 |
| 12 | `to-tickets` (adapted) | 2 |
| 13 | `dbt-tdd` skill | 3, 8 |
| 14 | `setup-lds-repo` skill | 6, 9, 10 |
| 15 | Install docs and v0.1.0 release | all |

Later stages (v0.2.0 to v0.4.0) are in [the PRD, section 10](PRD.md#10-roadmap-after-v010), each with its own issues.

After v0.1.0, when the repo moves to the organisation: turn on `CODEOWNERS` (from `CODEOWNERS.example`) and branch protection on `main`.

Tasks 3, 4, 8, 11 and 12 can proceed in parallel once task 2 has merged.

## 1. Requirements (this PR)

grill-me and grilling copied verbatim with MIT notice; `SOURCES.md`; this PRD and plan.
**Done when:** you approve the PRD and plan.

## 2. Skeleton and repo CI

README (what this is; install and contribute sections as stubs to be filled by task 15), CONTRIBUTING (adding a team plugin folder; the new-skill checklist), CHANGELOG (Keep a Changelog format, `Unreleased`), `CODEOWNERS.example`, `.claude-plugin/marketplace.json`, `core/.claude-plugin/plugin.json`; move grill-me and grilling into `core/skills/` and update `SOURCES.md`. CI on Ubuntu: a stdlib Python check that every `SKILL.md` has `name` and `description` frontmatter, a "do not use when" statement, and is under 500 words; a check that every PR changes `CHANGELOG.md`.
**Test:** marketplace added locally and the core plugin's skills list; CI fails on a deliberately bad skill and a PR without a CHANGELOG entry.

## 3. Synthetic dbt fixture

`tests/fixtures/dbt_project/`: one synthetic CSV seed, one model, one expected-output seed and a singular test, DuckDB `dev` target only, pinned `dbt-duckdb`. CI job runs `dbt build`.
**Test:** CI green; deliberately breaking the model makes the test fail.

## 4. Git guardrail hook

`guardrails/hooks/git_guard.py` (stdlib Python): parses the Bash command (including `git -C`, extra spaces, chained commands) and blocks the list in PRD 5.4; allows feature-branch pushes. Table-driven tests of commands to block and allow. CI on Ubuntu and Windows. `SOURCES.md` entry marked adapted.
**Test:** every row of the table; manual run in a Claude Code session.

## 5. dbt-target and Snowflake hook

`guardrails/hooks/dbt_guard.py`: allows `dbt` only with targets on the repo's allow-list (read from a small config file, default `dev` only when it is DuckDB); blocks an absent target when the profile default is not allow-listed; blocks `snow`, `snowsql` and Python one-liners importing the Snowflake connector. Tests use the fixture from task 3.
**Test:** table-driven tests on Ubuntu and Windows; `dbt build` on the fixture still allowed.

## 6. Settings template, sandbox and gitleaks

`guardrails/settings.template.json` based on `lds.datapoints`: deny rules for credential files and Snowflake targets; both hooks wired with a Windows-safe Python call; sandbox enabled with Snowflake hosts blocked and credential paths unreadable (verify the exact keys against current Claude Code documentation). `guardrails/gitleaks.toml`, a pre-commit config snippet and a GitHub Actions workflow template.
**Test:** in a session using the template, `cat ~/.snowflake/x.p8`, a request to a Snowflake host, and `dbt build --target prod` are all refused; gitleaks catches a planted fake key in a test fixture.

## 7. Dogfood

Apply the template to this repo's `.claude/settings.json` and pre-commit; add the gitleaks workflow to this repo's CI.
**Test:** blocked commands are refused in this repo's sessions; CI green.

## 8. `standards/dbt.md`

The shared rules in PRD 5.7, each with what enforces it (a hook, a CI check, or "review" where nothing can yet). Cites the LDS repos where each rule comes from.
**Test:** reviewed against the five existing `CLAUDE.md` files (`CLAUDE.md` at the root of `BillWoodNHS/lds.core.engine`, `BillWoodNHS/lds.data-ingestion`, `BillWoodNHS/lds.transform.conformed`, `BillWoodNHS/lds.datapoints` and `NHSISL/LondonDataService.reference`); nothing contradicts them except where the PRD is deliberately stricter, recorded in the PR. CI (`scripts/check_repo.py`, the `repo` job) fails if a PRD 5.7 rule is missing, a rule names no enforcer or source, or a named hook, workflow job or deny rule does not exist (#40).

## 8b. More dbt standards

Added 2026-12-16 (#46), to land before task 13. Four rules in `standards/dbt.md`: engine-specific SQL in macros (exceptions only by an `lds-exception` comment pointing to an issue), no database or warehouse names in model configs, a committed `env.example`, and single-column macros returning an expression without an alias; and a `## Guidance` chapter preferring standard ANSI SQL. `scripts/check_dbt_project.py` (stdlib Python) checks the first three on a dbt project; this repo's CI runs it on the synthetic fixture, and its rollout to consuming repos is tracked on #43. `scripts/check_repo.py` accepts the guidance chapter.
**Test:** table-driven tests of the script and of the guidance check; the fixture, now with a dispatched macro, a var for its database and an `env.example`, still builds on DuckDB; the lds.core.engine variant and the templates still pass `check_repo.py`.

## 9. `lds.core.engine` variant

`standards/variants/lds.core.engine.md`: only the deltas (generated files, `lds_engine.yml` TBC values, `environments/<env>.yml`, coverage floor, covering `lds.data-ingestion`); links to the base; no relaxed safety rule.
**Test:** read alongside the engine's `CLAUDE.md`; no duplication or conflict.
**Also:** a CI check that each variant links to the base and relaxes no safety rule (#41).

## 10. Templates

`templates/AGENTS.md` (the snippet a consuming repo adds: link to standards and variant, safety rules, definition of done) and `templates/CLAUDE.md` (`@AGENTS.md` plus Claude-specific notes).
**Test:** rendered for `lds.core.engine` as a worked example, not committed there.

## 11. `to-spec` (adapted)

Writes the spec to `docs/requirements/` and optionally a GitHub issue; British English; references the standards; no upstream setup dependency. `SOURCES.md` records changes.
**Test:** run on a synthetic change request (for example, add a yes/no column to the fixture model).

## 12. `to-tickets` (adapted)

GitHub issues only; dependencies written in the issue body; each ticket names its test. `SOURCES.md` records changes.
**Test:** run on the spec from task 11's test.

## 13. `dbt-tdd` skill

`data-engineering/skills/dbt-tdd/`: write the synthetic input and expected output first, see the test fail, change the model, see it pass, run sqlfluff; DuckDB only; links to `standards/dbt.md`; says when not to use it. `data-engineering/.claude-plugin/plugin.json`.
**Test:** add a yes/no column to the fixture model test-first; record the run in the PR.

## 14. `setup-lds-repo` skill

Merges the settings template into a repo's existing settings (reports differences, never removes a stricter rule), installs hooks and the gitleaks pre-commit config, adds the `AGENTS.md` snippet and variant link, writes the dbt target allow-list (proposing every target its `profiles.yml` files show as DuckDB: `lds.reference`'s integration tests, for example, use a DuckDB target called `ci`), creates the `ai-assisted` label.
**Test:** run against a copy of the fixture project, and against a scratch copy of `lds.datapoints`'s settings to prove the merge keeps its stricter rules. No consuming repo is changed.

## 15. Install docs and release

README install section (adding the marketplace, pinning a tag, running `setup-lds-repo`), release notes, CHANGELOG `0.1.0`, tag `v0.1.0`, and a migration checklist for the move to the organisation (`CODEOWNERS`, branch protection on `main`).
**Test:** follow the README from scratch in a clean scratch repo.
