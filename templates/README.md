# Templates

The agent instructions a consuming repo adds. `AGENTS.md` is the source of truth for any agent; `CLAUDE.md` imports it and adds only what is specific to Claude Code ([PRD 5.8](../docs/requirements/PRD.md#58-agent-instructions)).

| File | Goes in a consuming repo as | What it holds |
| --- | --- | --- |
| [`AGENTS.md`](AGENTS.md) | a section of `AGENTS.md` (the file is created if there is none) | Links to the standards and the repo's variant, the safety rules, and the definition of done |
| [`CLAUDE.md`](CLAUDE.md) | `@AGENTS.md` at the top of `CLAUDE.md`, and a section of it | Where the guardrails come from, and how to run git and gh under them |

The repo's own notes (commands, folders, how it meets the standards) go outside the marked sections.

## Placeholders

`setup-lds-repo` fills these in. Each is written `{{LDS_NAME}}`: upper case, so it cannot be mistaken for dbt Jinja such as `{{ ref('model') }}`, and visible if left unfilled.

| Placeholder | Filled with | Example |
| --- | --- | --- |
| `{{LDS_TAG}}` | The tag of this repo the consuming repo pins | `v0.1.0` |
| `{{LDS_VARIANT}}` | The repo's variant, the file name in [`standards/variants/`](../standards/variants/) without `.md` | `lds.core.engine` |

A repo with no variant drops the line that holds `{{LDS_VARIANT}}`. The repo URL (`https://github.com/BillWoodNHS/lds.platform.skills`) is written in full, not a placeholder: GitHub redirects the old links if the repo moves, and the migration checklist covers updating it. The comments `lds.platform.skills {{LDS_TAG}}: begin` and `lds.platform.skills: end` mark each section, so an update can replace it whole.

CI (`scripts/check_repo.py`) fails if a template uses any other placeholder or writes one without its braces, has a relative link (it would break in the consuming repo), links into this repo without pinning `{{LDS_TAG}}`, links to a file or heading that does not exist, leaves out a link to a safety rule, or if `CLAUDE.md` does not start with `@AGENTS.md`.
