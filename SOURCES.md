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
| Local path | `.claude/skills/grill-me/` |
| Status | Adopted verbatim |

Files copied: `SKILL.md`, `agents/openai.yaml`.

Changes: none to the upstream files. We added `LICENSE` (the upstream MIT licence) to meet the notice requirement.

Known dependency: upstream `grill-me` is a thin wrapper. Its `SKILL.md` only says `Call the Skill tool with "grilling"`, and the interview procedure lives in the separate upstream skill `skills/productivity/grilling/`. That skill has **not** been installed, so `grill-me` will not work alone until `grilling` is adopted or `grill-me` is rewritten to hold the procedure itself.
