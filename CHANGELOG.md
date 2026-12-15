# Changelog

All notable changes to this repository are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the repository uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- This repo now runs under its own guardrails: `.claude/settings.json` (from the template, with hooks run from `guardrails/hooks/`), `.gitleaks.toml` extending `guardrails/gitleaks.toml`, the gitleaks pre-commit entry and the secrets-scan workflow. `tests/test_dogfood.py` fails if they drift from what the repo ships. It also runs the hook commands in this repo's own settings and checks that they block a push to `main` and a dbt run against `prod`.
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

- Settings template: `git commit`, `git push`, `git fetch`, `git pull` and `gh` now run outside the sandbox, because they need the developer's signing key and GitHub login. The hooks and deny rules still check them.
- Both hooks now also check commands run with Claude Code's PowerShell tool on Windows.
- PRD 5.5: Claude Code runs in WSL2 on Windows laptops, so the sandbox is always on (reversible).
- The git guardrail's command parsing moved to `guardrails/hooks/shell_parse.py`, shared by both hooks. No change in what it blocks.
- `grill-me` and `grilling` moved from `.claude/skills/` into the `lds-core` plugin (`core/skills/`).
- `grilling` description now says when not to use it.
