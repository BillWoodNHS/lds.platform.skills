---
name: to-spec
description: "Turn the current conversation into a spec in docs/requirements/ and, if asked, a GitHub issue: no interview, just synthesis of what you have already discussed. Use once a change has been talked through (for example after grilling). Do not use to gather requirements from scratch, or to split a spec into tickets."
disable-model-invocation: true
---

This skill takes the current conversation and your understanding of the codebase and produces a spec. Do NOT interview the user; just synthesise what you already know.

## Process

1. Explore the repo to understand the current state of the code, if you have not already. Read the standards its `AGENTS.md` links to: the LDS dbt standards and the repo's variant, pinned to a tag. Follow them; do not repeat them in the spec. If `AGENTS.md` links to none, say so. Use the repo's own vocabulary and respect its decision records.

2. Sketch the seams at which you will test the change. Prefer existing seams to new ones, and the highest seam possible; the ideal number is one. For a dbt model, the seam is synthetic input and expected output with a test comparing them (standards rule `test-first`).

Check with the user that these seams match their expectations.

3. Write the spec using the template below, in British English, to `docs/requirements/<short-name>.md`. Never overwrite an existing file. Use synthetic examples only (rule `synthetic-data`). Anything undecided goes under Open Questions as a placeholder, never a guessed value (rule `no-invented-values`).

4. Ask whether to also open a GitHub issue. If yes, create it with `gh api` (REST): title from the Problem Statement, body the spec plus its file path. Do not use any other tracker.

<spec-template>

## Problem Statement

The problem the user faces, from the user's perspective.

## Solution

The solution, from the user's perspective.

## User Stories

A LONG, numbered list of user stories, each in the form:

1. As an <actor>, I want a <feature>, so that <benefit>

<user-story-example>
1. As a data analyst, I want to know whether a patient is active, so that I can leave inactive patients out of a count
</user-story-example>

Cover every aspect of the change.

## Implementation Decisions

The decisions made, such as: the models or modules to build or change; their interfaces, columns and contracts; schema changes; architectural decisions; clarifications from the developer.

Do NOT include file paths or code snippets; they go out of date quickly.

Exception: a prototype snippet that encodes a decision more precisely than prose (a schema, a state machine): inline its decision-rich part and say it came from a prototype.

## Testing Decisions

- What makes a good test: test external behaviour, not implementation details
- Which models or modules will be tested, and at which seam
- Prior art: similar tests in the repo

## Out of Scope

What this spec does not cover.

## Open Questions

Each undecided value, its placeholder, and who decides it.

## Further Notes

Anything else about the change.

</spec-template>
