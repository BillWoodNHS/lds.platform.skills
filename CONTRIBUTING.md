# Contributing

This repository holds skills, hooks and standards for agentic coding at London Data Service. Data Engineering maintains `core/` and the data engineering folders. Other teams are welcome to add their own plugin folder by pull request.

## Pull request rules

- One change per PR, on its own branch from `main`.
- Every PR adds an entry under `[Unreleased]` in `CHANGELOG.md`. CI fails without one.
- CI must pass: `python scripts/check_repo.py` and `python -m unittest discover -s tests`. Run both before you push.
- Use British English.
- No secrets, credentials, real account names or patient data anywhere, including examples. Use synthetic data only.
- Nothing may depend on the Anthropic API from CI or any organisational pipeline.

## Versioning

The whole repository has one semver version, released as a git tag (`vX.Y.Z`). Every `plugin.json` carries that version, and CI checks they match.

- **Major:** a change a consuming repo must act on, such as a stricter mandatory setting, or a skill removed or renamed.
- **Minor:** a new skill, hook or standard, or new behaviour that existing users do not have to act on.
- **Patch:** fixes and wording.

The maintainer sets the version when releasing; contributors only add CHANGELOG entries.

## Adding a skill

A skill must:

1. Do one job.
2. Have frontmatter with `name` (the same as its folder) and a `description` that says when to use it **and when not to** ("Do not use ..."). Skills with `disable-model-invocation: true`, which only a person can start, may leave out the "when not" part.
3. Stay under 500 words. Put detail other agents can use in standards or `AGENTS.md`-style files and link to them, rather than repeating it.
4. If copied or adapted from elsewhere, check the licence first, keep any required notice (for example a `LICENSE` file in the skill folder), and add an entry to `SOURCES.md`: upstream path, commit, date, and what you changed.
5. Be tested by hand on a small synthetic scenario, with the result recorded in the PR.

CI checks points 2 and 3. Reviewers check the rest.

## Changing the dbt standards

[`standards/dbt.md`](standards/dbt.md) has one `###` heading per rule, in a fixed format that `scripts/check_repo.py` reads:

```markdown
### rule-id: A short statement of the rule

What the rule asks, in a sentence or two.

**Enforced by:** hook `guardrails/hooks/dbt_guard.py`; deny `Bash(snowsql *)`; CI `.github/workflows/checks.yml` job `changelog`; review
**Sources:** lds.datapoints, lds.reference
```

- The rule ID is lower case with hyphens. The rules in PRD 5.7 are listed by ID in `PRD_RULES` in `scripts/check_repo.py`: change that list and the PRD together.
- `Enforced by` lists one or more enforcers, separated by `;`: `hook` (a file in `guardrails/hooks/` that a hook in `guardrails/settings.template.json` runs), `CI` (a workflow file in `.github/workflows/` or `guardrails/workflows/`, and a job in it), `deny` (a rule in `guardrails/settings.template.json`'s `permissions.deny`), or `review` where nothing automatic covers the rule. CI fails if a named hook, workflow, job or deny rule does not exist.
- `Sources` names the LDS repos the rule comes from, separated by commas.
- `Safety: yes` marks a rule that keeps real data and accounts out of reach. The safety rules are listed in `SAFETY_RULES` in `scripts/check_repo.py`: change that list and the tags together.
- Advice that nothing enforces goes under the `## Guidance` chapter at the end, in the same `### id: Title` form but with no `Enforced by` or `Safety` line. It is not a rule: variants cannot extend it, and it is not listed in `PRD_RULES`.
- Where a rule can be checked on a dbt project by a script, add the check to `scripts/check_dbt_project.py` (stdlib Python, one file, so consuming repos can copy it) with table-driven tests in `tests/test_check_dbt_project.py`, and name the CI job `dbt-standards` as an enforcer. Consuming repos keep `review` as well until they run the script in CI (#43); `setup-lds-repo` copies it, pinned to the release tag, as it does the hooks. Run it as `python scripts/check_dbt_project.py [--exclude GLOB ...] [path ...]`: `--exclude` (repeatable) skips projects whose folder matches the glob, relative to the path given, such as synthetic test fixture projects. The checks are line and pattern checks with known limits that review covers: exception comments are one line only, and the dict form of `config()`, flow-style YAML and branching on the target through a variable are not caught.

## Adding a standards variant

A variant, `standards/variants/<repo>.md`, holds only what differs for one repo (or a few that share code). It extends the base and never relaxes it. Detail that belongs to one repo, such as commands and folders, stays in that repo's own `AGENTS.md` or `CLAUDE.md`. CI (`scripts/check_repo.py`) fails a variant that:

- does not link to the base as `](../dbt.md)`, or is over 500 words;
- has a `###` rule heading that is not `### extends base-rule-id: ...` (a base rule it adds to) or `### new-rule-id: ...` (a rule the base does not have); a new rule must not reuse a base rule's ID;
- names a safety rule anywhere, in any capitals or with `_` for `-`, including in a heading, a link anchor or code. A variant cannot touch a safety rule at all;
- defines a base rule anywhere but a `###` heading: a heading of another level (`##`, `####` and so on) or bold text that starts with a base rule's ID, with or without `extends`, in any capitals or with `_` for `-`. Every rule in a variant is a `###` heading.

Each rule in a variant has the same `Enforced by` and `Sources` lines as a base rule.

These checks are structural: they do not read what a rule says. Review reads every variant for anything that weakens the base, and covers two known limits of the check:

- a new rule whose ID starts with a safety rule's ID (for example `### local-duckdb-ci: ...`) passes;
- a new rule that restates a base or safety rule under a reworded ID (for example `### localduckdb: ...`) passes.

## Adding a plugin for your team

1. Create a top-level folder named after your area, for example `analytics/`. Create it only when you have a skill to put in it, not as a placeholder.
2. Add `<folder>/.claude-plugin/plugin.json` with a `name` (prefix it `lds-`), a `description`, and the repository's current `version`.
3. Add your skills under `<folder>/skills/<skill-name>/SKILL.md`.
4. List the plugin in `.claude-plugin/marketplace.json`, with `"source": "./<folder>"`.
5. Add your team to `CODEOWNERS.example` for your folder.

Skills in `core/` must be useful to every team. Anything specific to one discipline belongs in that discipline's folder.

## Review

The repository is in a personal account for now, so review is by agreement with the maintainer. When it moves to the organisation, `CODEOWNERS.example` becomes `CODEOWNERS` and branch protection on `main` requires owner review.
