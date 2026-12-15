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

## Adding a plugin for your team

1. Create a top-level folder named after your area, for example `analytics/`. Create it only when you have a skill to put in it, not as a placeholder.
2. Add `<folder>/.claude-plugin/plugin.json` with a `name` (prefix it `lds-`), a `description`, and the repository's current `version`.
3. Add your skills under `<folder>/skills/<skill-name>/SKILL.md`.
4. List the plugin in `.claude-plugin/marketplace.json`, with `"source": "./<folder>"`.
5. Add your team to `CODEOWNERS.example` for your folder.

Skills in `core/` must be useful to every team. Anything specific to one discipline belongs in that discipline's folder.

## Review

The repository is in a personal account for now, so review is by agreement with the maintainer. When it moves to the organisation, `CODEOWNERS.example` becomes `CODEOWNERS` and branch protection on `main` requires owner review.
