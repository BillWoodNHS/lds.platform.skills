# Changelog

All notable changes to this repository are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the repository uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- `to-spec` skill in `lds-core`, adapted from `mattpocock/skills` (MIT): turns a change already discussed into a spec in `docs/requirements/` and, if asked, a GitHub issue. Follows the standards the repo's `AGENTS.md` links to, in British English, with synthetic examples and an Open Questions section instead of guessed values; no dependency on upstream setup skills. Changes from upstream are in `SOURCES.md` (#11).
- `templates/AGENTS.md` and `templates/CLAUDE.md`: the sections a consuming repo adds. `AGENTS.md` links to the dbt standards and the repo's variant at a pinned tag, states the safety rules and gives a definition of done; `CLAUDE.md` imports it (`@AGENTS.md`) and adds only how the Claude Code guardrails work. `setup-lds-repo` fills in two placeholders, `{{LDS_TAG}}` and `{{LDS_VARIANT}}` (see `templates/README.md`). `scripts/check_repo.py` now fails a template that uses another placeholder or writes one without its braces, has a relative link, links into this repo without pinning the tag (in any form of its URL), links to a file or heading that does not exist, leaves out a safety rule, or a `CLAUDE.md` that does not start with `@AGENTS.md` (#10).
- `standards/variants/lds.core.engine.md`: what differs from the dbt standards for lds.core.engine and lds.data-ingestion (pytest and synthetic fixture projects for engine code, TBC placeholders in `lds_engine.yml` and the environment files, generated lds-engine output, platform names only in `environments/<env>.yml`, real ones only once given, and the coverage floor). `standards/dbt.md` now tags its safety rules (`synthetic-data`, `local-duckdb`, `no-usage-stats`) with `**Safety:** yes`. `scripts/check_repo.py` fails a variant that does not link to `../dbt.md`, is over 500 words, restates a base rule instead of writing `### extends rule-id`, extends an unknown rule, names a safety rule, or defines a base rule anywhere but a `###` heading (#41). The format is in CONTRIBUTING.
- `standards/dbt.md`: the shared dbt rules from PRD 5.7, each with its enforcer (hook, CI job, deny rule or review) and the LDS repos it comes from; adds turning off dbt's anonymous usage statistics, and running dbt on local DuckDB only. `scripts/check_repo.py` now fails if a PRD 5.7 rule is missing, a rule names no enforcer or source, or a named hook, workflow job or deny rule does not exist (a hook must also be run by the settings template). The format is in CONTRIBUTING.
- This repo now runs under its own guardrails: `.claude/settings.json` (from the template, with hooks run from `guardrails/hooks/`), `.gitleaks.toml` extending `guardrails/gitleaks.toml`, the gitleaks pre-commit entry and the secrets-scan workflow. This repo also protects `guardrails/hooks/` and `guardrails/gitleaks.toml`, from both Claude's Edit tool and shell writes, because its live hooks and gitleaks rules are there. `tests/test_dogfood.py` fails if these settings drift from the template plus those protections. It also runs the hook commands in this repo's own settings and checks that they block a push to `main` and a dbt run against `prod`.
- Settings template (`guardrails/settings.template.json`): deny rules for credential files, Snowflake CLIs, merging or approving PRs and editing guardrail files; both hooks for the Bash and PowerShell tools, failing closed if Python is missing or a hook crashes; the sandbox on, failing closed, with Snowflake hosts and credential paths blocked.
- Secrets scanning: `guardrails/gitleaks.toml` (gitleaks defaults plus secrets written into YAML), a pre-commit entry and a CI workflow with a pinned, checksum-verified gitleaks.
- dbt and Snowflake guardrail hook (`guardrails/hooks/dbt_guard.py`): allows dbt only against allow-listed targets that `profiles.yml` shows are local DuckDB; blocks `snow`, `snowsql` and `python -c` imports of the Snowflake connector.
- Roadmap after v0.1.0 (PRD section 10): v0.2.0 completes the workflow, v0.3.0 reviews the planning and knowledge skills, v0.4.0 researches data engineering skills.
- Synthetic dbt fixture (`tests/fixtures/dbt_project/`) on local DuckDB: one seed, one model, an expected-output seed and a singular test. CI builds it and checks that a deliberately broken model fails.
- Git guardrail hook (`guardrails/hooks/git_guard.py`), adapted from `mattpocock/skills`: blocks force-push, deleting remote branches, pushing to `main` or `master`, `reset --hard`, `clean -f`, `branch -D`, `checkout .` and `restore .`; allows feature-branch pushes. Tested on Ubuntu and Windows in CI.
- README, CONTRIBUTING (PR rules, versioning, adding a skill or a team plugin) and `CODEOWNERS.example` for the move to the organisation.
- Plugin marketplace (`.claude-plugin/marketplace.json`) with the `lds-core` plugin.
- `.gitignore` for Python, dbt and local secrets files.
- CI: `scripts/check_repo.py` checks the marketplace, plugin versions and every skill's frontmatter and length; a CHANGELOG entry is required on every PR.
- `grill-me` and `grilling` skills, copied unchanged from `mattpocock/skills` (MIT), with provenance in `SOURCES.md`.
- `docs/requirements/PRD.md` and `docs/requirements/plan.md`: requirements and the v0.1.0 plan agreed in a grilling session.

### Changed

- PRD 5.7: dbt's anonymous usage statistics turned off is now one of the shared standards.
- PRD 5.7 and `standards/dbt.md`: sqlfluff runs where a repo configures it, and is not required where a repo has not adopted it. Every consuming repo keeps a CHANGELOG with an `[Unreleased]` entry on every PR and releases with semver tags, pre-1.0 until its first; review enforces both in consuming repos until they have CI for them (#43).
- Settings template: `git commit`, `git push`, `git fetch`, `git pull`, `gh api` and a named list of `gh pr` and `gh issue` subcommands now run outside the sandbox, because they need the developer's signing key and GitHub login. Never the whole of `gh`, which can run any program through `gh alias` and `gh extension`. Sandboxed commands may no longer write to `.claude/`, `.git/hooks`, `.git/config` or the gitleaks files.
- Git guardrail hook: now also checks the commands that run outside the sandbox. It blocks git options that run a local program (`--upload-pack`, `--receive-pack`, `--exec`, remote helpers, `--recurse-submodules`), and git and gh reading files from outside the project. On the gh side it blocks merging and approving PRs however they are spelt, `gh alias`, `gh extension`, `gh auth` other than `status`, and `gh api` calls other than reads and a short list of PR and issue writes.
- Both hooks now also check commands run with Claude Code's PowerShell tool on Windows.
- PRD 5.5: Claude Code runs in WSL2 on Windows laptops, so the sandbox is always on (reversible).
- The git guardrail's command parsing moved to `guardrails/hooks/shell_parse.py`, shared by both hooks. No change in what it blocks.
- `grill-me` and `grilling` moved from `.claude/skills/` into the `lds-core` plugin (`core/skills/`).
- `grilling` description now says when not to use it.
