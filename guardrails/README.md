# Guardrails

Hooks, settings and secrets scanning that consuming repos commit, so the safe state does not depend on anyone remembering it. `setup-lds-repo` (a later v0.1.0 task) will install them; until then, follow [Install by hand](#install-by-hand).

## What is here

| File | Goes in a consuming repo as | What it does |
| --- | --- | --- |
| [`settings.template.json`](settings.template.json) | `.claude/settings.json` (merged with any existing settings) | Deny rules, the two hooks, and the sandbox |
| [`hooks/git_guard.py`](hooks/git_guard.py) | `.claude/hooks/git_guard.py` | Blocks force-push in any form, deleting remote branches, pushing to `main` or `master` (including a plain `git push` from them), `reset --hard`, `clean -f`, `branch -D`/`-M`, `checkout .`, `checkout -f` and `restore .` |
| [`hooks/dbt_guard.py`](hooks/dbt_guard.py) | `.claude/hooks/dbt_guard.py` | Blocks dbt against anything but an allow-listed **local DuckDB** target (read from `profiles.yml`, so a Snowflake target called `dev` is still blocked), the Snowflake CLIs `snow` and `snowsql`, and `python -c` that imports the Snowflake connector or Snowpark |
| [`hooks/shell_parse.py`](hooks/shell_parse.py) | `.claude/hooks/shell_parse.py` | Shared by both hooks: turns a command into the simple commands it would run (following `&&`, `bash -c`, `eval`, `$(...)`, backticks and wrappers such as `timeout`, and ignoring here-document bodies), and reports redirections and the substitutions the shell would run |
| [`gitleaks.toml`](gitleaks.toml) | `.gitleaks.toml` | gitleaks' default rules, plus passwords and passphrases written into YAML instead of `{{ env_var() }}`; hashed keys in SQL are not flagged |
| [`pre-commit-gitleaks.yaml`](pre-commit-gitleaks.yaml) | an entry in `.pre-commit-config.yaml` | Blocks a commit that adds a secret |
| [`workflows/secrets-scan.yml`](workflows/secrets-scan.yml) | `.github/workflows/secrets-scan.yml` | Scans each PR's commits in CI with a pinned, checksum-verified gitleaks; no third-party action or licence key |

## The layers

| Layer | Stops | Platforms |
| --- | --- | --- |
| **Sandbox** (`sandbox` in the settings) | Any command reaching `*.snowflakecomputing.com` or `*.snowflake.com`, and reading `~/.snowflake`, `~/.dbt/profiles.yml`, `~/.ssh` or a `.env`, `.env.*`, `.envrc`, `*.p8`, `*.pem` or `*.key` file anywhere in the project, whatever the command looks like; shell writes to `.claude/`, `.git/hooks`, `.git/config` and the gitleaks files | macOS, Linux, WSL2. **Not native Windows** (see below) |
| **Hooks** | The specific git, gh and dbt commands above, with a clear reason | Everywhere, for the Bash tool, and for the PowerShell tool as a second layer should its deny rule be removed |
| **Deny rules** (`permissions.deny`) | Reading credential files (including `.env`, `.env.*`, `.envrc`, `*.p8`, `*.pem` and `*.key` in any folder) with Claude's tools or simple shell reads such as `cat`; the whole PowerShell tool (see [Windows](#windows)); `snowsql`; merging or approving PRs with `gh`; editing `.claude/`, `.gitleaks.toml`, `.pre-commit-config.yaml` and the secrets-scan workflow | Everywhere |
| **gitleaks** | Secrets in commits, at commit time and in CI | Everywhere |

`failIfUnavailable: true` makes Claude Code refuse to start when the sandbox cannot run, instead of quietly running commands without it. `allowUnsandboxedCommands: false` stops an agent asking to run a command outside it.

Hooks and deny rules stop an agent's **mistakes**; they read command text, so a script written to disk and then run can get past them. The sandbox is the layer that does not depend on reading the command. The hard boundary is still that agents never hold Snowflake credentials (PRD 5.2).

## Environment files

Agents may not read `.env` or `.env.*` in any folder of the project: the root, a dbt project in a subfolder, or deeper. Two layers enforce this:

- The deny rules `Read(**/.env)` and `Read(**/.env.*)`. Claude Code reads these with gitignore syntax relative to the folder Claude Code was started in, so `**/` matches that folder and every folder below it ([Claude Code permissions](https://code.claude.com/docs/en/permissions)). They cover Claude's Read tool and the shell reads Claude Code recognises, such as `cat`, `head` and `tail`.
- `./**/.env` and `./**/.env.*` in `sandbox.filesystem.denyRead`, where `./` means the project root ([sandbox paths](https://code.claude.com/docs/en/settings-reference)). These also stop sandboxed commands the deny rules cannot see, such as `grep -r` or a Python script. They do not cover the commands that run outside the sandbox; for those, `git_guard.py` refuses credential files as input (see below).

`.envrc` (direnv's file, which often holds secrets) and the private-key files `*.p8`, `*.pem` and `*.key` are denied in the same way, with `Read(**/.envrc)`, `Read(**/*.p8)`, `Read(**/*.pem)`, `Read(**/*.key)`, `./**/.envrc`, `./**/*.p8`, `./**/*.pem` and `./**/*.key` (PRD 5.2.4). Every `Read(...)` deny rule has a `denyRead` entry, and a test fails if the two lists drift apart. The sandbox entries start with `./` on purpose: on Linux and WSL2 a wildcard in `denyRead` "works only after the first directory name of the entry's full path", and the documentation's own example is that `/**/*.pem` "covers nothing" ([where wildcards work in sandbox paths](https://code.claude.com/docs/en/settings-reference)). `./` resolves to the project root, so the wildcard comes after its first directory name.

`.env.*` covers `.env.example` too, and Claude Code cannot allow one file back once a deny rule matches. That is why each dbt project commits `env.example`, with no leading dot (rule `env-example` in [`standards/dbt.md`](../standards/dbt.md)): it stays readable.

A sandbox entry that matches a folder hides everything in it, so a virtualenv folder named `.env` cannot be read or run from by sandboxed commands either. Name virtualenvs `.venv`. Sandboxed tools that load `.env` themselves, such as `docker compose` or python-dotenv, will not see it.

Start Claude Code from the repo root. The deny rules do not cover a `.env` above the folder it was started in.

## Commands that run outside the sandbox

A few commands run outside the sandbox (`excludedCommands`), because they need the developer's commit-signing key and GitHub login, which the sandbox hides:

- `git commit`, `git push`, `git fetch` and `git pull`;
- `gh api`, and the `gh pr` and `gh issue` subcommands that create, view, list, comment on, edit or review (the exact list is in the template). Never the whole of `gh`: `gh alias` and `gh extension` can run any program.

Everything else, dbt included, stays sandboxed.

An excluded command has none of the sandbox's limits, so `git_guard.py` checks each one before it runs. It blocks:

- force-pushing, deleting remote branches and pushing to `main` or `master`;
- git options that run a local program: `--upload-pack`, `--receive-pack`, `--exec`, remote helpers (`helper::address`) and `--recurse-submodules`;
- reading a file from outside the project or the temporary folder: `git commit -F`, `--template` and `--pathspec-from-file`, `gh … --body-file`, and `gh api -F field=@file` or `--input`;
- reading a credential file, even one inside the project: `.env`, `.env.*` and `.envrc` in any folder (not `env.example`), `*.p8`, `*.pem`, `*.key`, and anything under `~/.snowflake`, `~/.ssh` or at `~/.dbt/profiles.yml`. This applies to the same options, with `--body-file` checked in every `gh` subcommand, and to a link that points at such a file. A relative path is read from the folder that `git -C` or an earlier `cd` in the same command names. A file with other hard links is blocked, because its name does not show what it is. The list is `CREDENTIAL_FILES` in `git_guard.py`; it holds exactly the template's `Read(...)` deny rules, and a test fails if the two drift apart. When the hook cannot tell which file a path names (a variable, a wildcard such as `.e*`, or `~user`), it blocks;
- `gh pr merge`, approving a PR (`gh pr review -a` or `--approve`, or an `APPROVE` review through `gh api`), `gh alias`, `gh extension` and `gh auth` other than `status`;
- `gh api` calls other than reads and a short list of PR and issue writes (`GH_API_WRITES` in `git_guard.py`), so no merges, code pushes, settings changes or GraphQL. `--hostname`, `--verbose`, full URLs and method-override headers are blocked too.

Because `git commit` runs `.git/hooks` and reads `.git/config` outside the sandbox, sandboxed commands may not write to either (`sandbox.filesystem.denyWrite`). A sandboxed `git config`, `git remote add` or `git branch --set-upstream-to` therefore fails; `git push -u` still sets the upstream, because it runs outside the sandbox. `.claude/` and the gitleaks files are write-protected in the same way, so a shell command cannot change them either.

### Run them plainly, on their own

Agents must run these commands plainly, on their own, from the repo root: `git commit -m …`, `git commit -F docs/msg.txt`, `git push -u origin <branch>`, `gh api … -F body=@/tmp/body.md`. `git_guard.py` blocks every other form of a command in `excludedCommands` (`OUTSIDE_SANDBOX` in the hook; a test keeps the two lists the same), because outside the sandbox each could read any file or run any program:

| Form | Example | Why |
| --- | --- | --- |
| Redirection | `git commit -F - < .env`, `<<EOF`, `<<<`, `> log`, `2>/dev/null`, PowerShell `*> log` | Feeds a file to git or gh, or writes one. Only a copy of a file descriptor such as `2>&1` is allowed |
| git options before the subcommand | `git -c core.sshCommand=… push`, `--config-env`, `-C dir`, `--git-dir`, `--exec-path`, `--no-pager` | `-c` and `--config-env` can name a program (`core.sshCommand`, `core.hooksPath`, `core.fsmonitor`, `credential.helper`, `gpg.program`, `core.pager`) or a file (`include.path`, `commit.template`); `-C` and `--git-dir` use another repository's settings and hooks |
| gh options before the subcommand | `gh -R o/r pr view 34` | Write `gh pr view 34 -R o/r` |
| Variable prefix or wrapper | `GIT_SSH_COMMAND=… git push`, `GIT_CONFIG_*`, `GH_TOKEN=…`, `env`, `sudo`, `timeout`, `nice` | Variables do what `-c` does; wrappers hide them |
| Chained, piped or nested | `ln -s .env b.md && git commit -F b.md`, `cat .env \| git commit -F -`, `cd x && …`, `(…)`, `bash -c`, `eval` | The hook checks before the other command runs, so it cannot see what that command changes |
| `$(...)` or backticks | `git commit -m "$(cat .env)"` | Runs a command outside the sandbox. The one exception is a quoted here-document, `git commit -m "$(cat <<'EOF' … EOF)"`, whose body the shell does not expand, and only as message text: the value of `-m` or `--message` (git commit), `--body` or `--title` (gh), or `-f key=…` (gh api). Anywhere else its body could be an option (`--file=…`), a refspec (`+main`) or a file (`body=@…`) |
| `$` expansions | `git push origin $BRANCH`, `--forc${X:-e}`, `HEAD:ma$'\x69'n`, `git commit -m "Fix $HOME"`, `$GIT push` | The hook cannot tell what they hold. Put text with a `$` in single quotes |
| Brace expansion or a glob that matches files | `HEAD:{main,x}`, `{--force,}`, `--forc?` beside a file named `--force` | The shell turns them into other words. `gh api repos/{owner}/{repo}/…` is fine: braces without a comma or `..` stay as they are |
| PowerShell script blocks, splats and arrays | `git push origin {main}`, `@args`, `feature/x,main` | PowerShell turns these into other values; quote them. The hook also reads curly quotes and en dashes as PowerShell does, and every line as a command |
| Another folder | `git commit` after `cd sub` in an earlier command | The shell's folder carries over between commands; a repository in a subfolder has its own hooks |

There is no allow list for `git -c`. The Claude Code documentation says an `excludedCommands` entry uses `Bash(...)` rule syntax, and that `Bash(git push *)` does not match `git -c push.default=current push origin main` ([permissions](https://code.claude.com/docs/en/permissions)), so `git -c user.name=x commit` stays in the sandbox anyway; an allow list would add risk for no use. Commands that stay in the sandbox, such as `git -c color.ui=always status` or `cd transform && dbt build`, are unaffected.

The documentation says a call leaves the sandbox only when `excludedCommands` covers every command in it, and that a `cd`, a redirection other than a file-descriptor copy, a substitution, a subshell and a command name from a variable keep it sandboxed ([`sandbox.excludedCommands`](https://code.claude.com/docs/en/settings-reference#sandbox-excludedcommands)). It does not say how a variable prefix is treated. The hook does not rely on any of this: it blocks all these forms, so a change in Claude Code's matching cannot open a gap.

### Known limits

- **Quoted here-document markers** (#59). In Bash, a `<<WORD` inside quotes, with a later line equal to `WORD`, still hides the lines between from `shell_parse.py`, which cannot see quoting across lines. Under the rules above such a command is multi-line, so it is blocked when the visible part holds a command that runs outside the sandbox; per the documentation it stays sandboxed anyway.
- **Expansions in sandboxed git commands** (#60). The `$` expansion, brace expansion and glob checks above apply only to commands that run outside the sandbox. In commands that stay sandboxed, forms such as `git reset --ha${X:-rd}` or `git push --forc{e,}` behind a `cd` still get past the force-push and reset checks. The sandbox, not the hook, is the boundary for those commands.

## Windows

Developers use Windows laptops, so three things matter:

1. **The sandbox does not run on native Windows.** The Claude Code documentation lists macOS, Linux and WSL2. With this template, Claude Code started on native Windows **refuses to start** (`failIfUnavailable: true`). Run Claude Code inside WSL2, with `bubblewrap` and `socat` installed there (`sudo apt-get install bubblewrap socat`). Requiring WSL2 is the agreed default (PRD 5.5). It is reversible: setting `failIfUnavailable` to `false` would let native Windows run with only the hooks, deny rules and gitleaks.
2. **Hooks need Git for Windows and Python 3.** Claude Code runs hook commands in Git Bash on Windows; each hook's command finds `python3`, `python` or `py`. If Python is missing, or a hook crashes, the command is **blocked**, not let through.
3. **The PowerShell tool is denied.** Claude Code runs in WSL2 (PRD 5.5), where it uses the Bash tool, so the PowerShell tool has no legitimate use; it is opt-in on Linux and WSL and on by default on native Windows ([tools reference](https://code.claude.com/docs/en/tools-reference)). The template denies it with the bare rule `"PowerShell"`: "To match all uses of a tool, use only the tool name without parentheses", and "As a deny rule, both forms remove the tool from Claude's context"; "a bare `PowerShell` or `PowerShell(*)` matches every command" ([permissions](https://code.claude.com/docs/en/permissions)). A deny rule cannot be overridden by an allow rule at any level. The hooks cannot follow PowerShell forms such as dot-sourcing (`. git push …`), `iex '…'`, `Start-Process` and `cmd /c`, so the deny rule is the layer that counts. The hooks and the `PowerShell(...)` deny rules for `snowsql`, `gh` and `git push` stay as a second layer. This is reversible: if PRD 5.5 changes to allow native Windows, remove the one `"PowerShell"` deny rule (and set `failIfUnavailable` to `false`, as above).

## dbt target allow-list

`dbt_guard.py` reads `.claude/lds-guardrails.json` in the project:

```json
{"dbt": {"allowed_targets": ["dev"]}}
```

Without the file the allow-list is `["dev"]`. A target is allowed only if it is on the list **and** `profiles.yml` shows `type: duckdb`; the file cannot allow Snowflake. When the hook cannot tell which target or type a command would use (a Jinja default target, a YAML alias, no `profiles.yml`), it blocks and asks for an explicit `--target`.

## Install by hand

From the root of a consuming repo, with this repo checked out beside it as `../lds.platform.skills`:

```bash
mkdir -p .claude/hooks
cp ../lds.platform.skills/guardrails/hooks/{git_guard,dbt_guard,shell_parse}.py .claude/hooks/
cp ../lds.platform.skills/guardrails/gitleaks.toml .gitleaks.toml
mkdir -p .github/workflows
cp ../lds.platform.skills/guardrails/workflows/secrets-scan.yml .github/workflows/
```

Then merge `settings.template.json` into `.claude/settings.json` by hand, keeping any stricter local rule, add the entry from `pre-commit-gitleaks.yaml` to `.pre-commit-config.yaml`, and run `pre-commit install`. Add `.claude/lds-guardrails.json` if the repo's DuckDB target is not called `dev`.

Also turn off dbt's anonymous usage statistics, which send data to an outside host by default: set `flags: send_anonymous_usage_stats: false` in `dbt_project.yml`.

## Hook behaviour

Each hook reads Claude Code's `PreToolUse` JSON on stdin and exits with code 2 and a reason to block. When it cannot tell whether a command is safe (it cannot parse it, or cannot tell which branch a plain `git push` would push), it blocks. Hooks are standard-library Python 3; CI tests them with Python 3.12 and 3.13 on Ubuntu and Windows.
