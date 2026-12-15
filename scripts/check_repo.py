"""Check the marketplace, plugins and skills in this repository.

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


def check(root: Path) -> list[str]:
    errors: list[str] = []
    market_path = root / MARKETPLACE
    try:
        market = json.loads(market_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{MARKETPLACE.as_posix()}: cannot read: {exc}"]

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
