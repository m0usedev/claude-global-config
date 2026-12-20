"""docs 2.0.0: atomic notes with fixed metadata in groups with an index each, plus shared catalogs. Moves the notes
into the docs folder, adds the new labels and options to the config, gives every note its id, group and dates (taken
from the git history), creates the indexes and the catalogs, and renews the docs section of .claude/CLAUDE.md.
Descriptions, types and the old fields are left for Copilot and the user (see MIGRATION.md)."""

import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "scripts-tools", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))

import argparse
import re
import string
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import _systems
from _dates import STAMP, machine_timezone, timezone_of
from _frontmatter import Frontmatter, split_note
from _notes import Note, find_notes

SYSTEM_ID = "docs"
HIDDEN = (".", )
OLD_HEADER = re.compile(r"^## Documentation vault: (.*)$", re.MULTILINE)


def git_dates(instance: Path, note: Path, zone: ZoneInfo) -> tuple[str | None, str | None]:
    """
    Creation and last change of a note according to git (author dates, moved to the vault's time zone), or None if
    it isn't committed.
    """
    relative = note.relative_to(instance).as_posix()

    def log(*args: str) -> list[str]:
        result = subprocess.run(["git", "-C", str(instance), "log", *args, "--format=%aI", "--", relative],
                                capture_output=True, text=True)
        return result.stdout.split() if result.returncode == 0 else []

    created = log("--follow", "--diff-filter=A")
    changed = log("-1")
    stamp = lambda value: datetime.fromisoformat(value).astimezone(zone).strftime(STAMP)  # noqa: E731
    return (stamp(created[-1]) if created else None, stamp(changed[0]) if changed else None)


def file_stamp(path: Path, zone: ZoneInfo) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, zone).strftime(STAMP)


def claimed_by_other_systems(instance: Path) -> set[str]:
    """Top-level names that belong to other systems installed in the same folder (their folders and generated files)."""
    names = set()
    for config_path in (instance / ".claude" / "systems").glob("*.json"):
        if config_path.stem == SYSTEM_ID:
            continue
        labels = _systems.read_json(config_path).get("labels", {})
        for value in labels.get("folders", {}).values():
            names.add(Path(value).parts[0])
        for value in labels.get("names", {}).values():
            names.update({value, f"{value}.md", f"{value}.base"})
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    instance = Path(args.instance).expanduser().resolve()
    dry = args.dry_run
    prefix = "[dry run] " if dry else ""

    config = _systems.read_instance_config(instance, SYSTEM_ID)
    if config is None:
        sys.exit(f"no {SYSTEM_ID} config in {instance}")
    manifest = _systems.load_system(SYSTEM_ID)
    locale = manifest.locale(config.get("language", "en"))

    # 1. Config: the new labels and options
    labels = config.get("labels") or {}
    for group, values in locale["labels"].items():
        labels.setdefault(group, {})
        for key, value in values.items():
            labels[group].setdefault(key, value)
    options = config.setdefault("options", {})
    removed = options.pop("structure", None)
    options.setdefault("note_types", locale["defaults"]["note_types"])
    options.setdefault("catalog_fields", locale["defaults"]["catalog_fields"])
    shared = timezone_of(instance)  # the one of the other systems of the vault, so they all match
    options.setdefault("timezone", shared.key if shared else machine_timezone())
    zone = ZoneInfo(options["timezone"])
    config["labels"] = labels
    print(f"{prefix}config: labels added, options note_types, catalog_fields and timezone ({options['timezone']})"
          + (f", structure removed (was {removed})" if removed else ""))
    docs_folder = instance / labels["folders"]["docs"]
    catalog_folder = labels["folders"]["catalog"]

    # 2. Dates from git, before the notes move
    skip = claimed_by_other_systems(instance) | {docs_folder.name, catalog_folder}
    to_move = sorted(path for path in instance.iterdir()
                     if not path.name.startswith(HIDDEN) and path.name not in skip)
    notes_before = [note for entry in to_move
                    for note in ([entry] if entry.is_file() and entry.suffix == ".md" else find_notes(entry) if entry.is_dir() else [])]
    dates = {}
    for note in notes_before:
        created, changed = git_dates(instance, note, zone)
        target = docs_folder / note.relative_to(instance)
        dates[target] = (created or file_stamp(note, zone), changed or created or file_stamp(note, zone))

    # 3. Move everything that belongs to docs into the docs folder
    if to_move:
        print(f"{prefix}move into {docs_folder.name}/: {', '.join(path.name for path in to_move)}")
    if skip - {docs_folder.name, catalog_folder}:
        print(f"{prefix}left in place (other systems): {', '.join(sorted(skip - {docs_folder.name, catalog_folder}))}")
    attributes = _systems.missing_gitattributes(instance) if (instance / ".git").exists() else []
    if dry:
        if attributes:
            print(f"{prefix}.gitattributes would get: {', '.join(attributes)}")
        print(f"{prefix}notes: {len(notes_before)} would get id, group, dates and an empty description and type")
        print(f"{prefix}indexes, catalogs ({', '.join(dict.fromkeys(options['catalog_fields'].values()))}) and the "
              f"docs section of .claude/CLAUDE.md would be created")
        return
    docs_folder.mkdir(exist_ok=True)
    for path in to_move:
        path.rename(docs_folder / path.name)
    _systems.write_instance_config(instance, SYSTEM_ID, config)
    if attributes:
        _systems.add_gitattributes(instance)
        print(f".gitattributes: {', '.join(attributes)}")

    # 4. Indexes, catalogs and metadata, through the docs script
    import docs as docs_script
    vault = docs_script.DocsVault(_systems.Instance(SYSTEM_ID, instance, config))
    for line in vault.init():
        print(f"init: {line}")
    vault.refresh_all()
    field = vault.field
    extra_fields: dict[str, set] = {}
    next_number = 1
    for note_path in vault.notes():
        frontmatter, body = split_note(note_path.read_text())
        existing = frontmatter.to_dict()
        if not existing.get(field("id")):
            existing[field("id")] = f"docs_n_{next_number:04d}"
            next_number += 1
        created, changed = dates.get(note_path, (file_stamp(note_path, zone), file_stamp(note_path, zone)))
        stamp = datetime.now(zone).strftime(STAMP)
        values = {
            field("id"): existing[field("id")],
            field("group_id"): vault.group_id_of(note_path.parent),
            field("group"): vault.group_name(note_path.parent),
            field("description"): existing.get(field("description")),
            field("type"): existing.get(field("type")),
            **{name: existing.get(name) or [] for name in vault.catalog_fields},
            field("aliases"): existing.get(field("aliases")) or [],
            field("sources"): existing.get(field("sources")) or [],
            field("created"): existing.get(field("created")) or created,
            field("modified"): existing.get(field("modified")) or changed,
            field("metadata_modified"): stamp,
        }
        ordered = Frontmatter.from_dict(values)
        for key in frontmatter.keys():
            if key not in values:
                ordered.set(key, frontmatter.get(key))
                extra_fields.setdefault(key, set()).add(note_path.relative_to(docs_folder).as_posix())
        Note(note_path, ordered, body).save()
    vault.refresh_all()
    print(f"notes: {len(vault.notes())} with id, group and dates; write their description and type (MIGRATION.md)")
    for key, notes in sorted(extra_fields.items()):
        print(f"notes: old field '{key}' kept in {len(notes)} notes: map it to the new fields or remove it")

    # 5. The docs section of .claude/CLAUDE.md
    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    header = OLD_HEADER.search(text)
    description = header.group(1).strip() if header else manifest.name
    variables = {**_systems.template_vars(labels, options), "name": manifest.name, "system": SYSTEM_ID,
                 "language": config.get("language", "en"), "description": description}
    body = string.Template(manifest.template("CLAUDE.md")).safe_substitute(variables)
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text(_systems.upsert_section(text, SYSTEM_ID, body))
    print("rules: the docs section of .claude/CLAUDE.md now describes the new layout (the old index is in git)")

    # 6. Baseline for check: the files as the migration left them
    vault.problems(accept=True)


if __name__ == "__main__":
    main()
