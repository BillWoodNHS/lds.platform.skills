# PRD: lds.platform.skills v0.1.0

- Owner: Head of Data Engineering, London Data Service (LDS)
- Status: agreed in a grilling session, 2026-12-15
- Plan: [plan.md](plan.md)

## 1. Problem

LDS engineers use AI coding agents on repos that build NHS GP data products. Each repo has written its own rules for agents (`CLAUDE.md` files in `lds.core.engine`, `lds.data-ingestion`, `lds.transform.conformed`, `lds.datapoints` and `lds.reference`). The rules largely agree, but they are copied by hand, enforced unevenly, and mostly written as prose that an agent can ignore. Only `lds.datapoints` enforces anything with settings and hooks.

The biggest risk is outside any repo: **developers' Windows laptops hold production Snowflake credentials.** An agent running there can reach production and patient-level data unless something stops it.

## 2. Goals

1. One place that states how AI may change LDS data engineering code, and enforces it by automation wherever possible.
2. A safe default for every consuming repo: agents cannot reach Snowflake, cannot read credentials, and cannot do destructive git operations.
3. A disciplined working flow for agents: requirements first (grill-me), then a spec, then small tickets, then test-first dbt changes.
4. Shared dbt standards that skills link to rather than repeat, with short per-repo variants.
5. A structure other teams in the department can extend by pull request, without this team writing their skills.

## 3. Non-goals

- Software or app development skills. Other teams add those in their own folder by PR.
- Agent access to any Snowflake environment, including read-only dev (see section 7).
- Changing other LDS repos. Consuming repos adopt the skills later, when the skills are ready.
- Measuring benefit automatically in v0.1.0.
- Any dependency on the Anthropic API from CI or organisational pipelines.
- Model layering naming, masking and row-access conventions in the standards (left out deliberately; see section 9).
- Empty placeholder folders for teams or features that do not exist yet.

## 4. Principles

- Enforce by automation (hooks, settings, CI), not by people remembering.
- Default to the safe state: block unless allowed.
- No structure ahead of need: split or add only when there is a real forcing function.
- Semver for this repo, with a CHANGELOG entry on every PR.
- Tool-agnostic substance: rules live in `AGENTS.md`-style files and the standards; Claude-specific files point to them.
- Synthetic data only, no secrets or real account names, British English.

## 5. Decisions

### 5.1 Distribution and versioning

- This repo is a Claude Code **plugin marketplace**. Each top-level skills folder is one plugin: `core/` and `data-engineering/`. Other teams add a plugin folder by PR.
- **Skills come from the plugin; safety comes from committed settings.** Plugins can be switched off and cannot carry permission rules, so deny rules, sandbox settings and safety hooks are committed into each consuming repo's `.claude/settings.json`. The `setup-lds-repo` skill installs them.
- **One version for the whole repo** (semver, a git tag per release). Consuming repos pin a tag and update by PR. Plugins get their own versions only when a team needs an independent release.

### 5.2 Access to Snowflake and patient-level data

Facts: developer laptops hold production credentials; dev Snowflake holds pseudonymised data; target names cannot be trusted (`lds.data-ingestion` points its `dev`, `test`, `uat` and `prod` targets at one Snowflake connection); a `Read` deny rule does not stop `cat` in a shell; anything an agent reads is sent to the model provider.

Decisions:

1. **Agents get no Snowflake access in v0.1.0, in any environment.** Pseudonymised data is still personal data, so dev does not qualify.
2. A **dbt-target hook** allows `dbt` only with targets on a per-repo allow-list of local DuckDB targets. Anything else, including no explicit target when the default is not allow-listed, is blocked.
3. Snowflake command-line tools (`snow`, `snowsql`) and direct connector scripts are denied.
4. Claude Code's **sandbox** is enabled in the settings template, blocking network access to Snowflake hosts and file reads of credential locations (`~/.snowflake/**`, `~/.dbt/profiles.yml`, `*.p8`, `*.pem`, `.env*`). Exact settings keys are verified when building (task 6).
5. **Requirement outside this repo:** agents should run as a user, or in a container, with no Snowflake credentials. The repo states this; it cannot enforce it.
6. **Route to later access** (not v0.1.0): a dedicated agent service user and key; a read-only role limited to named databases that hold no patient-level or pseudonymised data; the sandbox allowing that one host only in repos that opt in. `lds.reference` (UKHFD reference share) is the first candidate.

### 5.3 Mandatory baseline for every consuming repo

- Git guardrail hook (5.4).
- dbt-target hook and Snowflake CLI deny rules (5.2).
- Sandbox settings and credential-file deny rules (5.2).
- Secrets scanning with gitleaks, as a pre-commit hook and in CI.
- GitHub branch protection on `main` (set by a repo admin; not automatable from here). Consuming repos in the organisation have it; this repo gets it when it moves to the organisation, because branch protection is not available on its current personal plan.
- Optional, later: scanning for patient identifiers such as NHS numbers.

The settings template starts from `lds.datapoints/.claude/settings.json`, generalised and tightened. `setup-lds-repo` **merges** it into existing settings, reports the differences, and never removes a stricter local rule.

### 5.4 Git guardrails

Rewritten (upstream's substring match blocks all pushes and is easy to get round). The hook blocks: force-push in any form, pushing to `main` or `master`, `reset --hard`, `clean -f`, `branch -D`, `checkout .`, `restore .`. It allows normal pushes to feature branches. It parses the command rather than matching text, and is tested against block and allow lists.

### 5.5 Platform

Developers use Windows laptops; CI uses Ubuntu by preference, with some Windows. Hooks are **standard-library Python 3**, invoked in a way that works on Windows without a `python3` command. This repo's CI runs on Ubuntu, with a Windows job for the hook tests.

**Claude Code runs in WSL2 on Windows laptops** (decided 2026-12-15). The sandbox does not run on native Windows, and the laptops are where production credentials sit, so the settings template keeps `sandbox.failIfUnavailable: true`: Claude Code refuses to start where the sandbox cannot run. This is reversible: relaxing it is a one-line change to the template, released as a new version, which consuming repos take when they update their pinned tag.

### 5.6 Testing approach for dbt

Agents test only on **local DuckDB with synthetic data**, as every LDS repo already does: a synthetic seed, an expected-output seed, then a singular test or a dbt unit test that fails first. Snowflake builds happen only in CI under a dedicated PR role. This repo carries a minimal synthetic dbt fixture (one source, one model, one test) for testing the hooks and the dbt-tdd skill.

### 5.7 Standards

- `standards/dbt.md` holds the rules the LDS repos already share: failing test first with a worked synthetic example and expected output; never invent values (placeholders and `docs/open-questions.md`); synthetic data only; contracts are law; yes/no columns named `is_`/`has_`; CHANGELOG entry on every PR and semver releases (every consuming repo keeps a CHANGELOG; pre-1.0 until its first tag); sqlfluff runs where configured (each repo keeps its own dialect and rules; not required where a repo has not adopted it); never hand-edit generated files; dbt's anonymous usage statistics turned off (`send_anonymous_usage_stats: false`); engine-specific SQL lives in macros, not models, with exceptions only by an `lds-exception` comment that points to an issue; no database or warehouse names in model configs, only variables defined in one place; a committed `env.example` (not `.env.example`) listing every environment variable the project reads, names only; single-column macros return an expression without an alias. Added 2026-12-16 (#46).
- **Guidance is not a rule.** `standards/dbt.md` may end with a `## Guidance` chapter of advice with no enforcer, such as preferring standard ANSI SQL.
- **Variants extend, never relax.** A variant is short, lists only what differs for that repo, links to the shared file, and cannot weaken a safety rule. Detail that belongs to one repo stays in that repo's own `AGENTS.md` or `CLAUDE.md`.
- v0.1.0 ships the `lds.core.engine` variant (it also covers `lds.data-ingestion`).

### 5.8 Agent instructions

`AGENTS.md` is the source of truth in consuming repos. `CLAUDE.md` imports it (`@AGENTS.md`) and adds only Claude-specific notes. Skills link to the standards rather than repeat them.

### 5.9 Contribution and review

- `CONTRIBUTING.md` explains how a team adds its own plugin folder by PR.
- Bar for a new skill: frontmatter says when it should and should not trigger; under about 500 words; one job; `SOURCES.md` entry if it came from elsewhere; a manual test on a synthetic scenario recorded in the PR; a CHANGELOG entry. CI checks what it can (frontmatter, length, CHANGELOG entry).
- The repo sits in a personal account, so `CODEOWNERS` is not active. A commented `CODEOWNERS.example` is ready for the move to the organisation.

## 6. Skills

| Skill | Plugin | Status | Upstream | Notes |
| --- | --- | --- | --- | --- |
| `grill-me` | core | Adopted | `skills/productivity/grill-me` | Thin wrapper; calls `grilling` |
| `grilling` | core | Adopted | `skills/productivity/grilling` | The interview procedure |
| `to-spec` | core | Adapted | `skills/engineering/to-spec` | Writes `docs/requirements/`; GitHub issues only; no dependency on upstream setup skill |
| `to-tickets` | core | Adapted | `skills/engineering/to-tickets` | GitHub issues only; dependencies in the issue body |
| `setup-lds-repo` | core | New | Guided by `skills/engineering/setup-matt-pocock-skills` | Merges settings and hooks, adds `AGENTS.md` snippet and standards variant link, creates the `ai-assisted` label |
| `dbt-tdd` | data-engineering | New | Guided by `skills/engineering/tdd` | DuckDB and synthetic data only |
| Git guardrail hook | core | Adapted | `skills/misc/git-guardrails-claude-code` | Shipped as a hook in the settings template, not as a skill |
| `improve-codebase-architecture` | — | Skipped | `skills/engineering/improve-codebase-architecture` | TypeScript module design and HTML report; revisit after v0.1.0 |

Upstream is MIT licensed; each adopted or adapted skill keeps the licence notice and has a `SOURCES.md` entry.

## 7. Repo layout

```
lds.platform.skills/
  README.md  CONTRIBUTING.md  SOURCES.md  CHANGELOG.md  CODEOWNERS.example
  .claude-plugin/marketplace.json
  core/                    # plugin: requirements, planning, setup
    .claude-plugin/plugin.json
    skills/<skill>/SKILL.md
  data-engineering/        # plugin: dbt and Snowflake skills
    .claude-plugin/plugin.json
    skills/<skill>/SKILL.md
  guardrails/              # hooks, settings template, gitleaks config
  standards/               # dbt.md and per-repo variants
  templates/               # AGENTS.md and CLAUDE.md snippets
  tests/                   # hook tests and the synthetic dbt fixture
  docs/requirements/       # this PRD and the plan
```

Folders appear only when the task that needs them lands.

## 8. v0.1.0 definition of done

1. Skeleton: README (what, install, contribute), CONTRIBUTING, SOURCES, CHANGELOG, marketplace and plugin manifests, `CODEOWNERS.example`.
2. Guardrails: git hook, dbt-target hook, Snowflake CLI deny rules, settings template with sandbox, gitleaks config for pre-commit and CI; tested on Ubuntu and Windows.
3. `core` plugin: grill-me, grilling, to-spec, to-tickets, setup-lds-repo.
4. `data-engineering` plugin: dbt-tdd.
5. `standards/dbt.md` and the `lds.core.engine` variant.
6. `AGENTS.md` and `CLAUDE.md` snippets and install instructions.
7. This repo runs under its own guardrails.
8. Every adopted skill in `SOURCES.md`; licence resolved (MIT, notice kept).
9. Each skill manually tested on a synthetic scenario, with results in its PR.

## 9. Open decisions

| Decision | When |
| --- | --- |
| A better issue-management process than plain GitHub issues | After v0.1.0 |
| How to measure benefit (time to merge, review rounds, follow-up fixes) using the `ai-assisted` label | After v0.1.0 |
| `CODEOWNERS`, required reviewers and branch protection on this repo's `main` (not available on the current personal plan) | When the repo moves to the organisation |
| Agent access to Snowflake under the conditions in 5.2 | When a reference-only database and agent user exist |
| Removing production credentials from developer laptops | Outside this repo; owner to raise |
| Adoption by the NHSISL transform repos (TPP, EMIS, OLIDS_Enrichment, OLIDS_Share), which first need a CHANGELOG and `AGENTS.md` | After v0.1.0 |
| Model layering names, masking and row-access conventions | When a shared pattern exists |
| Optional patient-identifier scanning | After v0.1.0 |
| `improve-codebase-architecture` | After v0.1.0 |
| `to-questionnaire` (turn a question into a form for someone else, for example IG) | Not scheduled; raise when needed |

## 10. Roadmap after v0.1.0

Agreed 2026-12-15. v0.1.0 is unchanged. Each later stage starts only once the one before it has shipped, and each item is a GitHub issue labelled with its stage. Every upstream skill reviewed here comes from `mattpocock/skills` (MIT) at commit `4cf254eb8ad1036500595515332f8b3030c25cce` unless an issue says otherwise.

### v0.2.0: complete the workflow

| Item | Status | Notes |
| --- | --- | --- |
| `code-review` (#20) | Adapt | Two axes: standards (`standards/dbt.md` and variants) and spec (the issue or `docs/requirements/` spec). Replace the general code-smell list with SQL and dbt smells. Rename it, because Claude Code has a built-in `/code-review`. |
| `implement` (#21) | Adapt | Ticket, then `dbt-tdd`, then the review skill, then commit. |
| `diagnosing-bugs` (#22) | Adapt | Reproduce data bugs on DuckDB with synthetic data; keep the redaction rules; cut to under 500 words. |
| `pr` (#23) | Adapt | Add CHANGELOG and test-evidence lines. Its Summary section comes from Humanlayer's `show-me` skill (see upstream `CREDITS.md`): check that licence before adopting. |
| `lds.datapoints` and `lds.reference` standards variants (#24, #25) | New | Moved here from the open decisions. |
| Publish dbt docs as GitHub Pages (#47) | Review | Recommend adopt, adopt with conditions, or skip, after checking Pages visibility for private repos, an information governance view, how to build the catalog without an agent touching Snowflake, and who would use it. |

### v0.3.0: review how to adapt the planning and knowledge skills

Each item is a review, not a build: read the skill, try it on a realistic LDS scenario, and recommend adopt, adapt or skip, with what an adaptation would change. Building follows in a later issue if the recommendation is accepted.

| Item | Question to answer |
| --- | --- |
| `wayfinder` (#26) | Does planning large work as a map of decision tickets fit LDS, and how does it relate to the better issue process (section 9)? |
| `handoff` (#27) | Should agents hand work between sessions with a written note, and where may that note live given the redaction rules? |
| `triage` (#28) | Can its triage roles and labels become the better issue-management process (section 9)? |
| Decision records: `domain-modeling` and `grill-with-docs` (#29) | Should LDS repos keep a glossary and decision records (ADRs) alongside, or instead of, `docs/open-questions.md` and `docs/placeholders.md`? `grill-with-docs` is `grilling` that also writes those records, so the two are reviewed together. |

### v0.4.0: research data engineering skills

Research, from primary sources, what agent skills and guidance exist for data engineering beyond `mattpocock/skills` (for example for dbt, Snowflake, SQL linting and data quality), and recommend which to adopt, adapt or write. The output is a research note in `docs/research/` and a set of follow-up issues (#30). Licence checks and `SOURCES.md` rules apply to anything adopted.
