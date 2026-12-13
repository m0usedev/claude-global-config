"""tasks 1.3.0: standard Markdown links in every system. Updates the Links rule of the tasks section of
.claude/CLAUDE.md, makes Obsidian create Markdown links with relative paths, and converts the wikilinks already in the
body of the task, contact and project notes."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
from pathlib import Path

import _notes
import _systems

SYSTEM_ID = "tasks"
# Folders of the instance whose notes belong to this system (keys of labels.folders)
FOLDER_KEYS = ('tasks', 'contacts', 'projects', 'templates')
LINKS_HEADING = "### Links"
LINKS_RULE = 'In the body of the notes, write standard Markdown links with the path relative to the current note, spaces as `%20`: `[text](../Folder/Note%20name.md)`, `[text](#Heading%20name)`, `[text](folder/file.png)`. Never `[[...]]` in the body: every system follows the same rule. Properties are the only exception and always use `[[Note name]]`, because it is the only form Obsidian treats as a link there. The scripts follow the same rule.'


def update_rules(instance: Path, prefix: str, dry_run: bool) -> None:
    """The Links subsection of the system's section asks for standard Markdown links."""
    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    start, end = _systems.section_markers(SYSTEM_ID)
    if start not in text or end not in text:
        print(f"{prefix}rules: no {SYSTEM_ID} section in {rules}, nothing to change")
        return
    before, rest = text.split(start, 1)
    section, after = rest.split(end, 1)
    if LINKS_HEADING in section:
        head, links = section.split(LINKS_HEADING, 1)
        # The subsection runs until the next heading or the end of the section
        following = re.search(r"\n#{1,3} ", links)
        tail = links[following.start():] if following else ""
        updated = head + LINKS_HEADING + "\n\n" + LINKS_RULE + "\n" + tail
    else:
        updated = section.rstrip("\n") + "\n\n" + LINKS_HEADING + "\n\n" + LINKS_RULE + "\n"
    if updated == section:
        print(f"{prefix}rules: the Links section already asks for standard Markdown links")
        return
    print(f"{prefix}rules: the Links section now asks for standard Markdown links")
    if not dry_run:
        rules.write_text(before + start + updated + end + after)


def update_obsidian(vault: Path, prefix: str, dry_run: bool) -> None:
    """Obsidian creates links the same way: standard Markdown with the relative path."""
    settings = _notes.obsidian_markdown_links(vault)
    if settings is None:
        print(f"{prefix}obsidian: already creates Markdown links with relative paths (or the folder isn't a vault)")
        return
    print(f"{prefix}obsidian: .obsidian/app.json → useMarkdownLinks true, newLinkFormat relative")
    if not dry_run:
        (vault / ".obsidian" / "app.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def convert_notes(notes: list[Path], vault: Path, prefix: str, dry_run: bool) -> None:
    """The wikilinks already in the body of the notes become standard Markdown links. Properties stay as they are."""
    changed, unresolved = _notes.convert_notes_wikilinks(notes, vault, dry_run)
    print(f"{prefix}notes: wikilinks converted to Markdown links in {len(changed)} of {len(notes)} notes")
    for note, link in unresolved:
        print(f"{prefix}notes: left as is in {note.relative_to(vault)}: {link} (the note doesn't exist or its name is repeated)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    instance = Path(args.instance).expanduser()
    prefix = "[dry run] " if args.dry_run else ""
    config = _systems.read_instance_config(instance, SYSTEM_ID)
    if config is None:
        sys.exit(f"no {SYSTEM_ID} config in {instance}")
    vault = _notes.vault_of(instance, instance)
    folders = config.get("labels", {}).get("folders", {})
    notes = [note for key in FOLDER_KEYS if key in folders for note in _notes.find_notes(instance / folders[key])]

    update_rules(instance, prefix, args.dry_run)
    update_obsidian(vault, prefix, args.dry_run)
    convert_notes(notes, vault, prefix, args.dry_run)


if __name__ == "__main__":
    main()
