"""docs 1.2.0: standard Markdown links in every system. Removes the `links` option (Markdown is now the only style),
updates the links line of the docs section of .claude/CLAUDE.md, makes Obsidian create Markdown links with relative
paths, and converts the wikilinks already in the body of the vault's notes."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
from pathlib import Path

import _notes
import _systems

SYSTEM_ID = "docs"
LINKS_LINE = "Link notes with standard Markdown links. "
OLD_LINKS_LINE = re.compile(r"Link notes with `[a-z]+` links\. ")
ANCHOR = "Follow the docs:docs skill"


def update_config(instance: Path, config: dict, prefix: str, dry_run: bool) -> None:
    """The `links` option is gone: Markdown is the only style."""
    options = config.get("options", {})
    if "links" not in options:
        print(f"{prefix}config: no links option, nothing to remove")
        return
    print(f"{prefix}config: remove the links option (it was {options['links']})")
    del options["links"]
    if not dry_run:
        _systems.write_instance_config(instance, SYSTEM_ID, config)


def update_rules(instance: Path, prefix: str, dry_run: bool) -> None:
    """The header of the docs section asks for standard Markdown links. Warns if the index still mentions wikilinks."""
    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    start, end = _systems.section_markers(SYSTEM_ID)
    if start not in text or end not in text:
        print(f"{prefix}rules: no {SYSTEM_ID} section in {rules}, nothing to change")
        return
    before, rest = text.split(start, 1)
    section, after = rest.split(end, 1)
    if LINKS_LINE in section:
        updated = section
        print(f"{prefix}rules: the docs section already asks for standard Markdown links")
    elif OLD_LINKS_LINE.search(section):
        updated = OLD_LINKS_LINE.sub(LINKS_LINE, section, count=1)
        print(f"{prefix}rules: the links line now asks for standard Markdown links")
    elif ANCHOR in section:
        updated = section.replace(ANCHOR, LINKS_LINE + ANCHOR, 1)
        print(f"{prefix}rules: add the links line to the docs section")
    else:
        updated = section
        print(f"{prefix}rules: '{ANCHOR}' not found in the docs section, add the links line by hand")
    if "wikilink" in updated.lower():
        print(f"{prefix}rules: the vault's index still mentions wikilinks: refresh its Conventions with the docs:index skill")
    if updated != section and not dry_run:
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

    update_config(instance, config, prefix, args.dry_run)
    update_rules(instance, prefix, args.dry_run)
    update_obsidian(vault, prefix, args.dry_run)
    convert_notes(_notes.find_notes(instance), vault, prefix, args.dry_run)


if __name__ == "__main__":
    main()
