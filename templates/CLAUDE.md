@AGENTS.md

<!-- lds.platform.skills {{LDS_TAG}}: begin. Added by setup-lds-repo; change it upstream, not here. -->
## Claude Code

- The sandbox, deny rules and the git and dbt hooks come from `.claude/settings.json`; see [the guardrails](https://github.com/BillWoodNHS/lds.platform.skills/blob/{{LDS_TAG}}/guardrails/README.md). Do not change `.claude/`: changes come from lds.platform.skills through `setup-lds-repo`.
- The dbt hook allows only the DuckDB targets listed in `.claude/lds-guardrails.json` (`dev` if that file is missing). Pass `--target` every time.
- `git commit`, `push`, `fetch` and `pull`, and the `gh` commands listed in the settings, need your signing key and GitHub login, so they run outside the sandbox, but only when the command starts with them. Run them as plain commands from the repo root: no `cd … &&`, `git -C` or environment-variable prefix.
<!-- lds.platform.skills: end -->
