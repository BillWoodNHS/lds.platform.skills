"""Check the marketplace, plugins, skills, dbt standards, standards variants and agent templates.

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
    "engine-neutral-models": "engine-specific SQL in macros, exceptions by lds-exception comment",
    "no-database-names": "no database or warehouse names in model configs",
    "env-example": "a committed env.example lists required environment variables",
    "macro-expressions": "single-column macros return an expression without an alias",
}
# The `## Guidance` chapter of standards/dbt.md: advice, not rules. Its `###` items name no
# enforcer and are not rules, so a variant cannot extend them.
GUIDANCE = re.compile(r"^## Guidance[ \t]*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
SOURCE_REPOS = {
    "lds.core.engine", "lds.data-ingestion", "lds.transform.conformed",
    "lds.datapoints", "lds.reference",
}
# The safety rules in standards/dbt.md, each tagged `**Safety:** yes` there. A variant may not
# extend, restate or name one. Change both together.
SAFETY_RULES = {"synthetic-data", "local-duckdb", "no-usage-stats"}
VARIANTS_DIR = Path("standards/variants")
MAX_VARIANT_WORDS = 500
BASE_LINK = re.compile(r"\]\(\.\./dbt\.md(?:#[^)\s]*)?\)")
RULE_HEADING = re.compile(r"### ([a-z0-9-]+): \S.*")
VARIANT_HEADING = re.compile(r"### (?:(extends) )?([a-z0-9-]+): \S.*")
# A heading of another level, or bold text, that starts like a rule: `#### contracts: ...`,
# `**extends contracts:** ...`. Its ID is checked against the base rule IDs.
OTHER_HEADING = re.compile(r"^(?:#{1,2}|#{4,6}) +(.*)$", re.MULTILINE)
BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__", re.DOTALL)
RULE_START = re.compile(r"(?:extends\s+)?`?([a-z0-9_-]+)`?\s*(?::|$)", re.IGNORECASE)
HOOK = re.compile(r"hook `([^`]+)`")
CI = re.compile(r"CI `([^`]+)` job `([^`]+)`")
DENY = re.compile(r"deny `([^`]+)`")

TEMPLATES_DIR = Path("templates")
AGENTS_TEMPLATE = "AGENTS.md"
CLAUDE_TEMPLATE = "CLAUDE.md"
# The placeholders setup-lds-repo fills in, written {{NAME}}. Change templates/README.md too.
PLACEHOLDERS = {"LDS_TAG", "LDS_VARIANT"}
PLACEHOLDER = re.compile(r"\{\{([^{}]*)\}\}")
REPO_URL = "https://github.com/BillWoodNHS/lds.platform.skills"
# Any URL that names this repo, in any capitals or form (http, www, raw.githubusercontent.com),
# so a link that is not exactly REPO_URL/blob/{{LDS_TAG}}/... is caught rather than missed.
REPO_LINK = re.compile(r"https?://[^)\s>]*lds\.platform\.skills\b[^)\s>]*", re.IGNORECASE)
# A Markdown link target: a relative one would break once the template is in another repo.
LINK_TARGET = re.compile(r"\]\(\s*<?([^)\s>]*)")
PINNED_LINK = re.compile(re.escape(REPO_URL)
                         + r"/(?:blob|tree)/\{\{LDS_TAG\}\}(?:/([^)#\s]*))?(?:#([^)\s]*))?")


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


def load_settings(root: Path) -> tuple[set[str], list[str], list[str]]:
    """Return the settings template's deny rules and hook commands, and any problem reading them."""
    errors: list[str] = []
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
    return deny, hooks, errors


def without_code(text: str) -> str:
    """Drop fenced code, so a `# comment` in it is not a heading and its words are not prose."""
    return re.sub(r"^```.*?^```", "", text, flags=re.MULTILINE | re.DOTALL)


def rule_sections(text: str) -> list[tuple[str, str]]:
    """Return (heading, body) for each `###` heading; a body ends at the next heading of any level."""
    parts = re.split(r"^(#{1,6} .*)$", without_code(text), flags=re.MULTILINE)
    return [(heading.rstrip(), body) for heading, body in zip(parts[1::2], parts[2::2])
            if heading.startswith("### ")]


def check_rule_fields(rel: str, rule: str, section: str, root: Path,
                      deny: set[str], hooks: list[str]) -> list[str]:
    """A rule names at least one enforcer that exists and at least one known source repo."""
    errors = []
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
    return errors


def check_guidance(rel: str, text: str, rules: set[str]) -> list[str]:
    """Each guidance item is a `### id: Title` heading with no enforcer or safety tag, and an ID
    that no rule uses."""
    errors = []
    seen = set()
    for heading, section in rule_sections(text):
        match = RULE_HEADING.fullmatch(heading)
        if not match:
            errors.append(f"{rel}: guidance heading '{heading.strip()}' is not in the form "
                          "'### guidance-id: Guidance'")
            continue
        item = match.group(1)
        if item in rules or item in seen:
            errors.append(f"{rel}: '{item}' appears more than once")
        seen.add(item)
        if field(section, "Enforced by") or field(section, "Safety"):
            errors.append(f"{rel}: guidance '{item}' names an enforcer or safety tag; a rule with "
                          "an enforcer goes under '## Rules'")
    return errors


def check_standards(root: Path, deny: set[str], hooks: list[str]) -> tuple[list[str], set[str]]:
    """Every PRD 5.7 rule is in standards/dbt.md, with a source and enforcers that exist, and
    exactly the rules in SAFETY_RULES are tagged as safety rules. Also returns the rule IDs.
    The `## Guidance` chapter holds advice with no enforcer, checked separately."""
    rel = STANDARDS.as_posix()
    try:
        text = (root / STANDARDS).read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{rel}: cannot read: {exc}"], set()
    errors = []
    seen = set()
    tagged = set()
    prose = without_code(text)
    guidance = "".join(m.group(1) for m in GUIDANCE.finditer(prose))
    for heading, section in rule_sections(GUIDANCE.sub("", prose)):
        match = RULE_HEADING.fullmatch(heading)
        if not match:
            errors.append(f"{rel}: heading '{heading.strip()}' is not in the form '### rule-id: Rule'")
            continue
        rule = match.group(1)
        if rule in seen:
            errors.append(f"{rel}: rule '{rule}' appears more than once")
        seen.add(rule)
        errors.extend(check_rule_fields(rel, rule, section, root, deny, hooks))
        safety = field(section, "Safety")
        if safety == "yes":
            tagged.add(rule)
        elif safety:
            errors.append(f"{rel}: rule '{rule}': '**Safety:**' must be 'yes' or left out")
    for rule, summary in PRD_RULES.items():
        if rule not in seen:
            errors.append(f"{rel}: PRD 5.7 rule '{rule}' ({summary}) has no '### {rule}: ...' entry")
    for rule in sorted(SAFETY_RULES - tagged):
        errors.append(f"{rel}: safety rule '{rule}' must be present and tagged '**Safety:** yes'")
    for rule in sorted(tagged - SAFETY_RULES):
        errors.append(f"{rel}: rule '{rule}' is tagged '**Safety:** yes' but is not in "
                      "SAFETY_RULES in scripts/check_repo.py; change both together")
    errors.extend(check_guidance(rel, guidance, seen))
    return errors, seen


def check_variant(path: Path, root: Path, base: set[str],
                  deny: set[str], hooks: list[str]) -> list[str]:
    """A variant links to the base, stays short, and only adds rules or extends base rules that
    are not safety rules. It does not name a safety rule, and every rule is a `###` heading."""
    rel = path.relative_to(root).as_posix()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return [f"{rel}: cannot read: {exc}"]
    errors = []
    if not BASE_LINK.search(text):
        errors.append(f"{rel}: must link to the base standards as '](../dbt.md)'")
    words = len(text.split())
    if words > MAX_VARIANT_WORDS:
        errors.append(f"{rel}: {words} words; keep a variant under {MAX_VARIANT_WORDS}")
    prose = without_code(text)
    # Any capitalisation, and `_` for `-`: `Local-DuckDB` and `local_duckdb` name the rule too.
    anchors = [a.lower().replace("_", "-") for a in re.findall(r"dbt\.md#([^)\s]+)", text)]
    for rule in sorted(SAFETY_RULES):
        spelled = re.escape(rule).replace(r"\-", "[-_]")
        named = re.search(rf"(?<![a-z0-9_-]){spelled}(?![a-z0-9_-])", text, re.IGNORECASE)
        linked = any(a == rule or a.startswith(f"{rule}-") for a in anchors)
        if named or linked:
            errors.append(f"{rel}: names safety rule '{rule}'; a variant may not extend, restate "
                          "or qualify a safety rule, which applies in full")
    defined = [m.group(1) for m in OTHER_HEADING.finditer(prose)]
    defined += [m.group(1) or m.group(2) for m in BOLD.finditer(prose)]
    for found in defined:
        start = RULE_START.match(found.strip())
        rule = start and start.group(1).lower().replace("_", "-")
        if rule in base:
            errors.append(f"{rel}: '{found.strip()}' defines base rule '{rule}' outside a '###' "
                          "heading; every rule in a variant is a '### ' heading")
    seen = set()
    for heading, section in rule_sections(text):
        match = VARIANT_HEADING.fullmatch(heading)
        if not match:
            errors.append(f"{rel}: heading '{heading.strip()}' is not in the form "
                          "'### extends base-rule-id: Rule' or '### new-rule-id: Rule'")
            continue
        extends, rule = match.groups()
        if rule in seen:
            errors.append(f"{rel}: rule '{rule}' appears more than once")
        seen.add(rule)
        if extends and rule not in base:
            errors.append(f"{rel}: extends '{rule}', which is not a rule in {STANDARDS.as_posix()}")
        elif not extends and rule in base:
            errors.append(f"{rel}: restates base rule '{rule}'; write '### extends {rule}: ...' "
                          "and say only what it adds")
        errors.extend(check_rule_fields(rel, rule, section, root, deny, hooks))
    return errors


def check_variants(root: Path, base: set[str], deny: set[str], hooks: list[str]) -> list[str]:
    folder = root / VARIANTS_DIR
    if not folder.is_dir():
        return []
    errors = []
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix == ".md":
            errors.extend(check_variant(path, root, base, deny, hooks))
        else:
            errors.append(f"{path.relative_to(root).as_posix()}: {VARIANTS_DIR.as_posix()}/ "
                          "holds only variant .md files")
    return errors


def heading_anchors(text: str) -> set[str]:
    """Return the anchor GitHub gives each Markdown heading: lower case, punctuation dropped,
    spaces as hyphens."""
    anchors = set()
    for match in re.finditer(r"^#{1,6} +(.*?) *$", without_code(text), re.MULTILINE):
        anchors.add(re.sub(r"[^\w\- ]", "", match.group(1).lower()).replace(" ", "-"))
    return anchors


def check_template_link(rel: str, link: str, root: Path) -> str | None:
    """A link into this repo is pinned to {{LDS_TAG}} and names a file and heading that exist.
    `{{LDS_VARIANT}}` in the path must match at least one variant."""
    match = PINNED_LINK.fullmatch(link)
    if not match:
        return f"{rel}: link '{link}' must be pinned as {REPO_URL}/blob/{{{{LDS_TAG}}}}/<path>"
    path, anchor = match.group(1) or "", match.group(2)
    pattern = path.replace("{{LDS_VARIANT}}", "*")
    if (PLACEHOLDER.search(pattern) or re.search(r"[*?\[\]]", path.replace("{{LDS_VARIANT}}", ""))
            or pattern.startswith("/") or ".." in Path(pattern).parts):
        return f"{rel}: link '{link}' has a path that cannot be checked"
    targets = sorted(root.glob(pattern)) if pattern else [root]
    if not targets:
        return f"{rel}: link '{link}' points to '{path}', which is not in this repo"
    if anchor:
        for target in targets:
            if not target.is_file() or anchor not in heading_anchors(
                    target.read_text(encoding="utf-8")):
                return (f"{rel}: link '{link}': '#{anchor}' is not a heading in "
                        f"{target.relative_to(root).as_posix()}")
    return None


def check_templates(root: Path) -> list[str]:
    """The AGENTS.md and CLAUDE.md templates use only known placeholders, link only to files and
    headings that exist at the pinned tag, link to every safety rule, and CLAUDE.md imports
    AGENTS.md."""
    folder = root / TEMPLATES_DIR
    if not folder.is_dir():
        return []
    errors = []
    for name in (AGENTS_TEMPLATE, CLAUDE_TEMPLATE):
        rel = (TEMPLATES_DIR / name).as_posix()
        try:
            text = (folder / name).read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            errors.append(f"{rel}: cannot read: {exc}")
            continue
        for found in PLACEHOLDER.findall(text):
            if found not in PLACEHOLDERS:
                errors.append(f"{rel}: unknown placeholder '{{{{{found}}}}}'; use one of "
                              f"{', '.join(f'{{{{{p}}}}}' for p in sorted(PLACEHOLDERS))}")
        rest = PLACEHOLDER.sub("", text)
        if "{{" in rest or "}}" in rest:
            errors.append(f"{rel}: has an unclosed '{{{{' or a stray '}}}}'")
        for bare in sorted(p for p in PLACEHOLDERS if p in rest):
            errors.append(f"{rel}: '{bare}' must be written '{{{{{bare}}}}}' to be filled in")
        for target in LINK_TARGET.findall(without_code(text)):
            if not re.match(r"https?://", target):
                errors.append(f"{rel}: link '{target}' must be a full https:// URL; a relative link "
                              f"breaks in a consuming repo")
        links = REPO_LINK.findall(text)
        errors.extend(problem for link in links if (problem := check_template_link(rel, link, root)))
        if name == AGENTS_TEMPLATE:
            anchors = {m.group(2) for link in links if (m := PINNED_LINK.fullmatch(link))
                       and m.group(1) == STANDARDS.as_posix() and m.group(2)}
            for rule in sorted(SAFETY_RULES):
                if not any(a.startswith(f"{rule}-") for a in anchors):
                    errors.append(f"{rel}: must link to safety rule '{rule}' in "
                                  f"{STANDARDS.as_posix()}")
        if name == CLAUDE_TEMPLATE and text.lstrip().split("\n", 1)[0].strip() != "@AGENTS.md":
            errors.append(f"{rel}: must start with '@AGENTS.md'")
    return errors


def check(root: Path) -> list[str]:
    deny, hooks, errors = load_settings(root)
    standards_errors, base = check_standards(root, deny, hooks)
    errors += standards_errors + check_variants(root, base, deny, hooks) + check_templates(root)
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
