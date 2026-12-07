"""logbook 1.1.0: add the Links section (write links in the vault's format) to the logbook section of .claude/CLAUDE.md."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "..", "scripts-tools", "tools"))

import argparse
from pathlib import Path

import _systems

SYSTEM_ID = "logbook"
LINKS_SECTION = """
### Links

In the body of the notes, write links in the format the vault uses (`useMarkdownLinks` in the vault's `.obsidian/app.json`). With `true`, use Markdown links (`[text](Note%20name.md)`, `[text](#Heading%20name)`, `[text](folder/file.png)`, spaces as `%20`) and never `[[...]]`. Otherwise, use wikilinks. Properties always use `[[Note name]]`: it is the only form Obsidian treats as a link there. The scripts follow the same rule.
"""
# Lines of the section written by older versions, and their new text
REPLACEMENTS = {
    "point to it (`↪ … [[YYYY-MM-DD]]`).": "point to it (`↪ …` and a link to that day).",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    instance = Path(args.instance).expanduser()
    prefix = "[dry run] " if args.dry_run else ""

    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    start, end = _systems.section_markers(SYSTEM_ID)
    if start not in text or end not in text:
        print(f"{prefix}rules: no {SYSTEM_ID} section in {rules}, nothing to change")
        return
    before, rest = text.split(start, 1)
    section, after = rest.split(end, 1)
    changed = False
    for old, new in REPLACEMENTS.items():
        if old in section:
            section = section.replace(old, new)
            print(f"{prefix}rules: update '{new}'")
            changed = True
    if "### Links" in section:
        print(f"{prefix}rules: the {SYSTEM_ID} section already has its Links section")
    else:
        section = section.rstrip("\n") + "\n" + LINKS_SECTION
        print(f"{prefix}rules: add the Links section to the {SYSTEM_ID} section")
        changed = True
    if changed and not args.dry_run:
        rules.write_text(before + start + section + end + after)


if __name__ == "__main__":
    main()
