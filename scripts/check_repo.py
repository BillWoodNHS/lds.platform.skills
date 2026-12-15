"""Check the marketplace, plugins, skills and dbt standards in this repository.

Standard-library Python only, so it runs in CI and on Windows laptops alike.
Usage: python scripts/check_repo.py [repo_root]
Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MAX_WORDS = 500
NEGATIVE = re.compile(r"\b(do not use|don't use|not for)\b", re.IGNORECASE)
MARKETPLACE = Path(".claude-plugin/marketplace.json")
PLUGIN_MANIFEST = Path(".claude-plugin/plugin.json")

STANDARDS = Path("standards/dbt.md")
SETTINGS_TEMPLATE = Path("guardrails/settings.template.json")
HOOKS_DIR = "guardrails/hooks/"
WORKFLOW_DIRS = (".github/workflows/", "guardrails/workflows/")
# The rules in PRD 5.7, by the ID each has in standards/dbt.md. Change both together.
PRD_RULES = {
    "test-first": "failing test first with a worked synthetic example",
    "no-invented-values": "never invent values",
    "synthetic-data": "synthetic data only",
    "contracts": "contracts are law",
    "yes-no-names": "yes/no columns named is_/has_",
    "changelog-semver": "CHANGELOG entry on every PR and semver releases",
    "sqlfluff": "sqlfluff runs where configured",
    "generated-files": "never hand-edit generated files",
    "no-usage-stats": "dbt anonymous usage statistics off",
}
SOURCE_REPOS = {
    "lds.core.engine", "lds.data-ingestion", "lds.transform.conformed",
    "lds.datapoints", "lds.reference",
}
RULE_HEADING = re.compile(r"### ([a-z0-9-]+): \S.*")
HOOK = re.compile(r"hook `([^`]+)`")
CI = re.compile(r"CI `([^`]+)` job `([^`]+)`")
DENY = re.compile(r"deny `([^`]+)`")


def frontmatter(text: str) -> dict[str, str] | None:
    """Return the simple `key: value` pairs of a SKILL.md frontmatter block."""
    match = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
    if not match:
        return None
    fields = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and not line.startswith((" ", "\t")):
            fields[key.strip()] = value.strip().strip("'\"")
    return fields


def check_skill(skill_md: Path, root: Path) -> list[str]:
    rel = skill_md.relative_to(root).as_posix()
    text = skill_md.read_text(encoding="utf-8")
    fields = frontmatter(text)
    if fields is None:
        return [f"{rel}: no frontmatter block"]
    errors = []
    folder = skill_md.parent.name
    if fields.get("name") != folder:
        errors.append(f"{rel}: frontmatter name must be '{folder}' (the folder name)")
    description = fields.get("description", "")
    if not description:
        errors.append(f"{rel}: frontmatter needs a description saying when to use the skill")
    manual_only = fields.get("disable-model-invocation", "").lower() == "true"
    if description and not manual_only and not NEGATIVE.search(description):
        errors.append(
            f"{rel}: description must also say when not to use the skill "
            "('Do not use ...'), unless disable-model-invocation is true"
        )
    words = len(text.split())
    if words > MAX_WORDS:
        errors.append(f"{rel}: {words} words; keep a skill under {MAX_WORDS}")
    return errors


def workflow_jobs(path: Path) -> set[str]:
    """Return the job IDs of a GitHub Actions workflow: the keys indented under `jobs:`.

    A small line parser, not YAML: it reads block-style `jobs:` as GitHub's own
    workflows are written, and ignores comments and quotes around job IDs.
    """
    jobs, in_jobs, indent = set(), False, None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = re.sub(r"\s+#.*$", "", line).rstrip()
        if not stripped.strip() or stripped.lstrip().startswith("#"):
            continue
        if not stripped.startswith((" ", "\t")):
            in_jobs = stripped == "jobs:"
            continue
        if in_jobs:
            width = len(stripped) - len(stripped.lstrip())
            indent = indent or width
            match = re.fullmatch(r"""(["']?)([A-Za-z0-9_-]+)\1:""", stripped.strip())
            if width == indent and match:
                jobs.add(match.group(2))
    return jobs


def inside(root: Path, rel: str, folders: tuple[str, ...]) -> bool:
    """True if `rel` is a file under one of `folders` of `root`, with no `..` way out."""
    path = (root / rel).resolve()
    return path.is_file() and ".." not in Path(rel).parts and any(
        path.is_relative_to((root / folder).resolve()) for folder in folders)


def hook_commands(settings: dict) -> list[str]:
    """Return the command of every hook in the settings template's `hooks`."""
    return [hook["command"] for groups in settings.get("hooks", {}).values() for group in groups
            for hook in group.get("hooks", []) if isinstance(hook.get("command"), str)]


def check_enforcer(item: str, root: Path, deny: set[str], hooks: list[str]) -> str | None:
    """Return a problem with one `Enforced by` item, or None if what it names exists."""
    if item == "review":
        return None
    if match := HOOK.fullmatch(item):
        path = match.group(1)
        if not inside(root, path, (HOOKS_DIR,)):
            return f"hook '{path}' is not a file in {HOOKS_DIR}"
        installed = f".claude/hooks/{Path(path).name}"
        if not any(installed in command for command in hooks):
            return (f"hook '{path}' is not run by any hook in {SETTINGS_TEMPLATE.as_posix()} "
                    f"(as {installed})")
        return None
    if match := CI.fullmatch(item):
        path, job = match.groups()
        if not inside(root, path, WORKFLOW_DIRS):
            return f"workflow '{path}' is not a file in {' or '.join(WORKFLOW_DIRS)}"
        try:
            jobs = workflow_jobs(root / path)
        except (OSError, ValueError) as exc:
            return f"workflow '{path}' cannot be read: {exc}"
        if job not in jobs:
            return f"workflow '{path}' has no job '{job}'"
        return None
    if match := DENY.fullmatch(item):
        if match.group(1) not in deny:
            return f"deny rule '{match.group(1)}' is not in {SETTINGS_TEMPLATE.as_posix()}"
        return None
    return (f"enforcer '{item}' is not one of: hook `path`, CI `workflow` job `id`, "
            "deny `rule`, review")


def field(section: str, name: str) -> str:
    match = re.search(rf"^\*\*{name}:\*\*(.*)$", section, re.MULTILINE)
    return match.group(1).strip() if match else ""


def check_standards(root: Path) -> list[str]:
    """Every PRD 5.7 rule is in standards/dbt.md, with a source and enforcers that exist."""
    rel = STANDARDS.as_posix()
    try:
        text = (root / STANDARDS).read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{rel}: cannot read: {exc}"]
    errors = []
    deny: set[str] = set()
    hooks: list[str] = []
    try:
        settings = json.loads((root / SETTINGS_TEMPLATE).read_text(encoding="utf-8"))
        deny = {rule for rule in settings["permissions"]["deny"] if isinstance(rule, str)}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"{SETTINGS_TEMPLATE.as_posix()}: cannot read permissions.deny: {exc!r}")
    else:
        try:
            hooks = hook_commands(settings)
        except (AttributeError, KeyError, TypeError) as exc:
            errors.append(f"{SETTINGS_TEMPLATE.as_posix()}: cannot read hooks: {exc!r}")

    # Each `###` heading starts a rule; it ends at the next heading of any level.
    # Fenced code is dropped first, so a `# comment` in it is not a heading.
    text = re.sub(r"^```.*?^```", "", text, flags=re.MULTILINE | re.DOTALL)
    parts = re.split(r"^(#{1,6} .*)$", text, flags=re.MULTILINE)
    seen = set()
    for heading, section in zip(parts[1::2], parts[2::2]):
        if not heading.startswith("### "):
            continue
        match = RULE_HEADING.fullmatch(heading.rstrip())
        if not match:
            errors.append(f"{rel}: heading '{heading.strip()}' is not in the form '### rule-id: Rule'")
            continue
        rule = match.group(1)
        if rule in seen:
            errors.append(f"{rel}: rule '{rule}' appears more than once")
        seen.add(rule)
        enforced = [item.strip() for item in field(section, "Enforced by").split(";") if item.strip()]
        if not enforced:
            errors.append(f"{rel}: rule '{rule}' has no '**Enforced by:**' line naming an enforcer")
        for item in enforced:
            if problem := check_enforcer(item, root, deny, hooks):
                errors.append(f"{rel}: rule '{rule}': {problem}")
        sources = [s.strip() for s in field(section, "Sources").split(",") if s.strip()]
        if not sources:
            errors.append(f"{rel}: rule '{rule}' has no '**Sources:**' line citing an LDS repo")
        for source in sources:
            if source not in SOURCE_REPOS:
                errors.append(f"{rel}: rule '{rule}': unknown source repo '{source}'")
    for rule, summary in PRD_RULES.items():
        if rule not in seen:
            errors.append(f"{rel}: PRD 5.7 rule '{rule}' ({summary}) has no '### {rule}: ...' entry")
    return errors


def check(root: Path) -> list[str]:
    errors: list[str] = check_standards(root)
    market_path = root / MARKETPLACE
    try:
        market = json.loads(market_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return errors + [f"{MARKETPLACE.as_posix()}: cannot read: {exc}"]

    versions = {}
    listed_dirs = set()
    for entry in market.get("plugins", []):
        name, source = entry.get("name"), entry.get("source")
        if not isinstance(source, str) or not source.startswith("./"):
            errors.append(f"marketplace plugin '{name}': source must be a ./ path in this repo")
            continue
        plugin_dir = (root / source).resolve()
        listed_dirs.add(plugin_dir)
        manifest_path = plugin_dir / PLUGIN_MANIFEST
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{source}/{PLUGIN_MANIFEST.as_posix()}: cannot read: {exc}")
            continue
        if manifest.get("name") != name:
            errors.append(f"{source}: plugin.json name '{manifest.get('name')}' != marketplace name '{name}'")
        versions[name] = manifest.get("version")
        if not (plugin_dir / "skills").is_dir():
            errors.append(f"{source}: no skills/ folder")

    if len(set(versions.values())) > 1:
        errors.append(f"plugins must share the repo version; found {versions}")

    for manifest_path in root.glob("*/.claude-plugin/plugin.json"):
        plugin_dir = manifest_path.parent.parent.resolve()
        if plugin_dir not in listed_dirs:
            errors.append(f"{plugin_dir.name}/: plugin is not listed in {MARKETPLACE.as_posix()}")

    for skill_md in sorted(root.glob("*/skills/*/SKILL.md")):
        errors.extend(check_skill(skill_md, root))
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else ".").resolve()
    errors = check(root)
    for error in errors:
        print(f"ERROR {error}")
    print("All checks passed." if not errors else f"{len(errors)} problem(s) found.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
