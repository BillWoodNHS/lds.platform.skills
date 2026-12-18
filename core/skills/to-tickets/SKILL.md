---
name: to-tickets
description: "Split a spec from to-spec (docs/requirements/<short-name>.md) or the current conversation into small GitHub issues, each naming its test and its blockers, created only once the user approves the full list. Use once a spec is agreed. Do not use to write a spec, gather requirements, or change existing issues."
disable-model-invocation: true
---

Split a spec into **tickets**: small GitHub issues, each reviewable alone and naming its **blockers**.

## Process

1. **Read the input**: the spec the user names (`docs/requirements/<short-name>.md`, from `to-spec`), its issue (`gh api repos/{owner}/{repo}/issues/<n>`), or else the current conversation. Tickets link back to the spec, so it must be committed or a GitHub issue; if neither, ask the user to commit it or open its issue (`to-spec`), and create nothing until then. Read the standards the repo's `AGENTS.md` links to (the LDS dbt standards and the repo's variant) and follow them without repeating them. If none, tell the user to run `setup-lds-repo`, then carry on without citing rule IDs.

2. **Draft vertical slices.** Each ticket:
   - cuts a narrow, complete path through every layer;
   - fits one pull request and one fresh context window;
   - names its test; for a dbt model, synthetic input, expected output and a test comparing them that fails first (rule `test-first`);
   - links back to the spec;
   - keeps the spec's open questions as placeholders (rule `no-invented-values`); deciding one can be its own ticket.

   Prefactoring goes first; a wide rename is the exception: expand, migrate callers in batches, then contract, each step blocked by the last.

3. **Propose labels.** List them with `gh api 'repos/{owner}/{repo}/labels?per_page=100'`; propose only those names, spelt exactly, or none. Never use another name (GitHub would silently create it); tell the user if a wanted label is missing.

4. **Show the full list, then wait.** Show every ticket in full (title, labels, body), numbered blockers first. Revise until the user approves the sizes, blockers and labels; create nothing before that.

5. **Create the issues** in that order, each `Blocked by` citing the blocker's real issue number, not its list number. Write each body to a temporary file and run `gh api -X POST repos/{owner}/{repo}/issues -f title='<title>' -F body=@<file>`, adding `-f 'labels[]=<label>'` per agreed label. If a call fails, stop and report what was created. Then list the new issues.

Never edit, label, comment on or close an existing issue. Use no tracker but GitHub issues.

<issue-template>

Spec: link to the committed spec, or its issue.

## What to build

The behaviour this ticket makes work, as the user sees it.

## Test

The seam and the test, as in step 2.

## Acceptance criteria

- [ ] Criterion 1
- [ ] The test failed before the change and passes after it

Blocked by: #N (one line per blocker, or `Blocked by: none`)

</issue-template>

Use British English and synthetic examples only (rule `synthetic-data`). No file paths or code snippets, except a prototype snippet that states a decision better than prose (say its source).
