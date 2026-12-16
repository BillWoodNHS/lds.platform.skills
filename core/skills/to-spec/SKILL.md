---
name: to-spec
description: "Turn the current conversation into a spec in docs/requirements/ and, if asked, a GitHub issue: no interview, just synthesis of what you have already discussed. Use once a change has been talked through (for example after grilling). Do not use to gather requirements from scratch, or to split a spec into tickets."
disable-model-invocation: true
---

Turn the current conversation and your understanding of the codebase into a spec. Do NOT interview the user; synthesise what you already know.

## Process

1. Explore the repo, if you have not already. Read the standards its `AGENTS.md` links to (the LDS dbt standards and the repo's variant, pinned to a tag) and follow them without repeating them. If it links to none, tell the user to run `setup-lds-repo` (or use the `lds.platform.skills` templates), then carry on without citing rule IDs. Use the repo's own vocabulary and respect its decision records.

2. Sketch the seams at which to test the change. Prefer existing seams, and the highest one; ideally just one. For a dbt model, the seam is synthetic input and expected output with a test comparing them (rule `test-first`). Confirm these seams with the user.

3. Write the spec from the template below, in British English, to `docs/requirements/<short-name>.md`. If that file exists, ask the user for another name; never overwrite. Use synthetic examples only (rule `synthetic-data`). Anything undecided goes under Open Questions as a placeholder, never a guessed value (rule `no-invented-values`). Also add each open question to `docs/open-questions.md` (create it if missing), linking to the spec.

4. Ask whether to also open a GitHub issue. If yes, create it with `gh api` (REST): title from the Problem Statement, body the spec's full text (it may not be committed yet). Use no other tracker.

<spec-template>

## Problem Statement

The user's problem, from their perspective.

## Solution

The solution, from the user's perspective.

## User Stories

A LONG, numbered list of user stories covering every aspect of the change, each in the form:

1. As an <actor>, I want a <feature>, so that <benefit>

<user-story-example>
1. As a data analyst, I want to know whether a patient is active, so that I can leave inactive patients out of a count
</user-story-example>

## Implementation Decisions

Decisions made: models or modules to build or change; their interfaces, columns and contracts; schema changes; architecture; clarifications from the developer.

No file paths or code snippets; they go stale.

Exception: a prototype snippet that states a decision more precisely than prose (a schema, a state machine): inline that part and say it came from a prototype.

## Testing Decisions

- Good tests check external behaviour, not implementation details
- Which models or modules will be tested, and at which seam
- Prior art: similar tests in the repo

## Out of Scope

What this spec does not cover.

## Open Questions

Each undecided value, its placeholder, and who decides it.

## Further Notes

Anything else about the change.

</spec-template>
