# Sources

Provenance for every skill or file adopted from outside this repository. Each entry records the upstream path, the commit it was copied from, the date, the licence, and what we changed.

## mattpocock/skills

- Upstream: https://github.com/mattpocock/skills
- Licence: MIT, Copyright (c) 2026 Matt Pocock. The MIT licence lets us copy, modify and redistribute, provided the copyright and permission notice is kept with every copy. A copy of the upstream `LICENSE` sits in each adopted skill's folder.

### grill-me

| Field | Value |
| --- | --- |
| Upstream path | `skills/productivity/grill-me/` |
| Copied from commit | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Last upstream change to this path | `fcf0071560d32913c9d4f820e0d7ca467c881619` (2026-08-15) |
| Copied on | 2026-12-15 |
| Local path | `core/skills/grill-me/` |
| Status | Adopted verbatim |

Files copied: `SKILL.md`, `agents/openai.yaml`.

Changes: none to the upstream files. We added `LICENSE` (the upstream MIT licence) to meet the notice requirement.

Dependency: upstream `grill-me` is a thin wrapper. Its `SKILL.md` only says `Call the Skill tool with "grilling"`, so it needs the `grilling` skill below.

### grilling

| Field | Value |
| --- | --- |
| Upstream path | `skills/productivity/grilling/` |
| Copied from commit | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Last upstream change to this path | `1fffdf0c54d934d4cde43044cdf7477ec5284dfd` (2026-12-09) |
| Copied on | 2026-12-15 |
| Local path | `core/skills/grilling/` |
| Status | Adapted |

Files copied: `SKILL.md`, `agents/openai.yaml`.

Changes:

- `SKILL.md` description: added "Do not use once requirements are agreed and the task is implementation, or for a quick factual question." Our skill bar (`CONTRIBUTING.md`) requires every skill an agent can start by itself to say when not to use it. 2026-12-15.
- Added `LICENSE` (the upstream MIT licence) to meet the notice requirement.

### to-spec

| Field | Value |
| --- | --- |
| Upstream path | `skills/engineering/to-spec/` |
| Copied from commit | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Last upstream change to this path | `5c89081d4bbeb3d039a42093653f90bb698d780e` (2026-08-19) |
| Copied on | 2026-12-16 |
| Local path | `core/skills/to-spec/` |
| Status | Adapted |

Files copied: `SKILL.md`, `agents/openai.yaml`.

Changes, all 2026-12-16:

- Description: says the skill writes to `docs/requirements/` and, if asked, a GitHub issue; when to use it (after a change has been talked through, for example after grilling); and when not to ("Do not use to gather requirements from scratch, or to split a spec into tickets"). `disable-model-invocation: true` kept, so only a person starts it.
- Removed the dependency on upstream `setup-matt-pocock-skills` (the issue tracker and triage label "should have been provided to you").
- The spec is written to `docs/requirements/<short-name>.md` (no date or issue number). If that file exists, the skill asks the user for another name and never overwrites. Publishing to an issue tracker became an optional GitHub issue, created with `gh api` (REST) only when the user says yes; its body is the spec's full text, because the spec may not be committed yet. Other trackers are ruled out. Dropped the `ready-for-agent` triage label; the issue gets no label (labelling belongs to `to-tickets`).
- Step 1 reads the standards the repo's `AGENTS.md` links to (the LDS dbt standards and the repo's variant, pinned to a tag) and follows them without repeating them. If it links to none, the skill tells the user to run `setup-lds-repo` (or use this repo's templates), then carries on without citing rule IDs. "Domain glossary" and "ADRs" became the repo's own vocabulary and decision records.
- Step 2 names the dbt test seam: synthetic input and expected output with a test comparing them (standards rule `test-first`).
- Step 3 requires British English, synthetic examples only (rule `synthetic-data`), and placeholders instead of guessed values (rule `no-invented-values`). Each open question is also added to `docs/open-questions.md` (created if missing), linking back to the spec; `docs/placeholders.md` is not written at spec stage.
- Step 2's confirmation with the user shortened to one sentence.
- Template: added an Open Questions section (each undecided value, its placeholder, who decides it); replaced the mobile-banking user-story example with a synthetic data-analyst one; condensed the Implementation Decisions list (dropped "API contracts" and "Specific interactions", added columns and contracts) and the prototype exception; reworded Testing Decisions for models as well as modules, and to name the seam each is tested at; merged "Cover every aspect of the change" into the user-story instruction; British spellings ("synthesise", "behaviour"). Shortened throughout to stay under the 500-word limit.
- `agents/openai.yaml`: unchanged.
- Added `LICENSE` (the upstream MIT licence) to meet the notice requirement.

### to-tickets

| Field | Value |
| --- | --- |
| Upstream path | `skills/engineering/to-tickets/` |
| Copied from commit | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Last upstream change to this path | `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777` (2026-11-29) |
| Copied on | 2026-12-16 |
| Local path | `core/skills/to-tickets/` |
| Status | Adapted |

Files copied: `SKILL.md`, `agents/openai.yaml`.

Changes, 2026-12-16 unless dated:

- Description: says the input is a spec from `to-spec` (`docs/requirements/<short-name>.md`) or the current conversation, that the output is GitHub issues created only once the user approves the full list, when to use it (once a spec is agreed) and when not to ("Do not use to write a spec, gather requirements, or change existing issues"). `disable-model-invocation: true` kept, so only a person starts it.
- Removed the dependency on upstream `setup-matt-pocock-skills` (the tracker and triage labels "should have been provided to you").
- GitHub issues only, created with `gh api` (REST), one `POST repos/{owner}/{repo}/issues` per ticket with the body passed from a file in the temporary folder; every call is allowed by `guardrails/hooks/git_guard.py`. Dropped the local-files tracker (`.scratch/.../issues/`) and its template, other trackers, native blocking links and sub-issues. Dependencies are `Blocked by: #N` lines in the issue body, and the issues are created in dependency order so each number exists, with each `Blocked by` line citing the blocker's real issue number, not its number in the draft list. If a call fails, the skill stops and reports what was created (upstream's "never retry" wording dropped as covered by "stop").
- Step 1 reads the standards the repo's `AGENTS.md` links to, as `to-spec` does, and tells the user to run `setup-lds-repo` if it links to none. Upstream step 2 ("Explore the codebase (optional)", with the domain glossary, ADRs and "Make the change easy, then make the easy change") dropped for length; its prefactoring point is kept in step 2. Reading an issue no longer says "and comments": `to-spec` puts the full spec in the issue body.
- 2026-12-18, maintainer's decision: before creating tickets, the spec must be committed or be a GitHub issue (for example one opened by `to-spec`), so every ticket's `Spec:` link works. If it is neither, as when the spec is only in the conversation, the skill asks the user to commit it or open its issue, and creates nothing until then. Wording elsewhere shortened to stay under 500 words.
- Each ticket must name its test (for a dbt model: synthetic input, expected output and a comparing test that fails first, rule `test-first`), link back to the spec, and keep the spec's open questions as placeholders (rule `no-invented-values`). "Sized to fit in a single fresh context window" kept, with "one pull request" added; "demoable or verifiable on its own" became "reviewable on its own"; the `<vertical-slice-rules>` tag and `# To Tickets` heading dropped.
- Labels: dropped the `ready-for-agent` triage label. The skill lists the repo's labels and proposes only names already in that list, or none; it never creates a label (GitHub would create an unknown name silently). The list is read with `per_page=100`, as the default page of 30 can miss labels.
- The "quiz the user" step became: show every ticket in full (title, labels, body) and create nothing until the user says yes. "Do NOT close or modify any parent issue" widened to never editing, labelling, commenting on or closing any existing issue.
- Wide-refactor (expand-contract) paragraph cut to one sentence; "Work the frontier" dropped.
- Issue template: "Parent" became a `Spec:` link to the committed spec or its issue; added a Test section and an acceptance criterion that the test failed first; `Blocked by` is one `Blocked by: #N` line per blocker. British English and synthetic examples only (rule `synthetic-data`). Shortened throughout to stay under the 500-word limit.
- `agents/openai.yaml`: unchanged.
- Added `LICENSE` (the upstream MIT licence) to meet the notice requirement.

### tdd (guidance for `dbt-tdd`)

| Field | Value |
| --- | --- |
| Upstream path | `skills/engineering/tdd/` |
| Upstream commit consulted | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Consulted on | 2026-12-19 |
| Local path | `data-engineering/skills/dbt-tdd/` |
| Status | Inspiration only |

No upstream text was copied or closely adapted, so there is no `LICENSE` in the skill folder. `dbt-tdd` is written for dbt from scratch; from upstream it takes only the ideas of a red-then-green loop, one behaviour per cycle, the least code that passes, and expected values worked out independently of the code under test. Upstream's general material (seams agreed with the user, mocking, refactoring outside the loop, TypeScript examples) is not used.

### git-guardrails-claude-code (as `guardrails/hooks/git_guard.py`)

| Field | Value |
| --- | --- |
| Upstream path | `skills/misc/git-guardrails-claude-code/` |
| Upstream commit consulted | `4cf254eb8ad1036500595515332f8b3030c25cce` (upstream `main` HEAD, 2026-12-15) |
| Last upstream change to this path | `321658273cb1d20b76026717d027d505790106d4` (2026-08-19) |
| Adapted on | 2026-12-15 |
| Local path | `guardrails/hooks/git_guard.py` |
| Status | Adapted (rewritten) |

No upstream file was copied; we kept the idea and the list of commands to block. The licence notice is kept in `guardrails/hooks/LICENSE.mattpocock-skills` and the hook's header.

Changes:

- Rewritten in standard-library Python (upstream is a bash script using `jq`), so it runs on Windows laptops.
- The command is tokenised instead of matched as text: `git -C dir`, extra spaces, chained commands, `bash -c`, `eval`, command substitutions and git aliases are all seen; here-document bodies (commit messages) are not mistaken for commands.
- Pushing to feature branches is allowed; upstream blocks every push. Force-push in every form, deleting remote branches and pushing to `main` or `master` are blocked.
- Also blocks `checkout -f`, `branch -M`, `branch -d --force`, and `restore` of the whole tree; `clean -n` (dry run) and `restore --staged .` are allowed.
- Shipped as a hook for the settings template, not as a skill that sets one up.
