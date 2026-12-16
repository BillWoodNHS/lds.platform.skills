---
name: to-tickets
description: "Split a spec from to-spec (docs/requirements/<short-name>.md) or the current conversation into small GitHub issues, each naming its test and its blockers, created only once the user approves the full list. Use once a spec is agreed. Do not use to write a spec, gather requirements, or change existing issues."
disable-model-invocation: true
---

Split a spec into **tickets**: small GitHub issues, each reviewable on its own and naming the tickets that **block** it.

## Process

1. **Read the input**: the spec the user names (`docs/requirements/<short-name>.md`, from `to-spec`), its issue (`gh api repos/{owner}/{repo}/issues/<n>`), or else the current conversation. Read the standards the repo's `AGENTS.md` links to (the LDS dbt standards and the repo's variant, pinned to a tag) and follow them without repeating them. If it links to none, tell the user to run `setup-lds-repo`, then carry on without citing rule IDs.

2. **Draft vertical slices.** Each ticket:
   - cuts a narrow but complete path through every layer, not one layer;
   - fits one pull request and one fresh context window;
   - names its test; for a dbt model, synthetic input, expected output and a test comparing them that fails first (rule `test-first`);
   - links back to the spec;
   - keeps the spec's open questions as placeholders (rule `no-invented-values`); deciding one can be its own ticket.

   Prefactoring goes first. A wide rename is the exception: expand, migrate callers in batches, then contract, each step blocked by the last.

3. **Propose labels.** List them with `gh api 'repos/{owner}/{repo}/labels?per_page=100'` and propose only names from that list, spelt exactly, or none. GitHub silently creates any other name, so never use one; tell the user if a label they want is missing.

4. **Show the full list, then wait.** Show every ticket in full (title, labels, body), numbered blockers first. Ask whether the size, blockers and labels are right, and revise until the user says yes. Create nothing before that.

5. **Create the issues** in that order, giving each `Blocked by` the blocker's real issue number, not its list number. For each, write the body to a file in the temporary folder and run `gh api -X POST repos/{owner}/{repo}/issues -f title='<title>' -F body=@<file>`, adding `-f 'labels[]=<label>'` per agreed label. If a call fails, stop and report what was created. Then list the new issues.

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

Use British English and synthetic examples only (rule `synthetic-data`). No file paths or code snippets, except a prototype snippet that states a decision better than prose (say where it came from).
