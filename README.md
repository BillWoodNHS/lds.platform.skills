# lds.platform.skills

Claude Code skills, hooks and standards for London Data Service (LDS) repos. This is the one place the team looks to find how AI coding agents may change our code, and what they must follow.

The rules are enforced by automation (hooks, settings and CI) wherever possible, not by agents or people remembering them. The substance stays tool-agnostic so other agents can use it too.

**Status:** pre-release. v0.1.0 is being built from [the PRD](docs/requirements/PRD.md) and [the plan](docs/requirements/plan.md), and tracked in [the v0.1.0 issues](https://github.com/BillWoodNHS/lds.platform.skills/issues?q=label%3Av0.1.0).

## What is here

| Folder | What it holds |
| --- | --- |
| `core/` | Plugin `lds-core`: team-agnostic skills for requirements, planning and repo setup |
| `data-engineering/` | Plugin `lds-data-engineering`: skills for dbt repos |
| `guardrails/` | Settings template, hooks and secrets scanning for consuming repos; see its [README](guardrails/README.md) |
| `standards/` | The [dbt standards](standards/dbt.md) every LDS dbt repo follows, and [variants](standards/variants/) that add to them for one repo |
| `templates/` | The `AGENTS.md` and `CLAUDE.md` sections a consuming repo adds: links to the standards, the safety rules and the definition of done; see its [README](templates/README.md) |
| `docs/requirements/` | The PRD and the v0.1.0 plan |
| `scripts/`, `tests/` | The checks CI runs on this repo, and a [synthetic dbt fixture](tests/fixtures/dbt_project/README.md) for testing hooks and skills |

### Skills

| Skill | Plugin | What it does |
| --- | --- | --- |
| `grill-me` | `lds-core` | Starts a `grilling` session. Run it yourself; an agent will not start it. |
| `grilling` | `lds-core` | Interviews you, a round of questions at a time, until a plan has no open decisions |
| `to-spec` | `lds-core` | Turns a change you have talked through into a spec in `docs/requirements/` and, if you ask, a GitHub issue. Run it yourself; an agent will not start it. |
| `to-tickets` | `lds-core` | Splits a spec into small GitHub issues, each naming its test and the issues that block it, and creates them only once you approve the list. Run it yourself; an agent will not start it. |
| `dbt-tdd` | `lds-data-engineering` | Changes a dbt model test-first on local DuckDB: synthetic input and expected output, a test that fails first, then the model change that makes it pass |

## Install

Full instructions, including the safety settings every consuming repo needs, come with v0.1.0. To try the skills now, in Claude Code:

```
/plugin marketplace add BillWoodNHS/lds.platform.skills
/plugin install lds-core@lds-platform-skills
/plugin install lds-data-engineering@lds-platform-skills
```

Skills do not make a repo safe on their own. Do not rely on this pre-release for that.

## Working on this repo

This repo runs under the guardrails it ships (`.claude/settings.json`), so Claude Code sessions here have the sandbox on and the git and dbt hooks active. On Windows, run Claude Code in WSL2 (see [guardrails/README.md](guardrails/README.md#windows)). Run `pre-commit install` once per clone for the secrets scan.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md). Every skill copied or adapted from elsewhere is listed in [SOURCES.md](SOURCES.md) with its licence. Changes are in [CHANGELOG.md](CHANGELOG.md).

## Licence

Skills adopted from [mattpocock/skills](https://github.com/mattpocock/skills) are MIT licensed; each keeps its `LICENSE` file. A licence for the rest of this repository is to be decided before the move to the organisation.
