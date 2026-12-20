"""tasks 1.4.0: contacts and projects become shared catalogs of the vault. Adds the catalog labels to the config,
moves the contact and project notes into the catalogs folder (fixing the links to them), gives them the common term
metadata instead of their fileClass, replaces the local path of each project (it only holds on one machine, and the
vault is shared) with its repository and, when the folder has another name, an alias, creates the catalog indexes and
renews the tasks section of .claude/CLAUDE.md. Tasks get a description (empty, to write with the user), and their
created and end dates get the time (from their history), plus modified dates; dates go in the vault's time zone (the
new timezone option). The template and the Bases view get the new fields, and every task is recorded as reviewed."""

import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "scripts-tools", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts"))

import argparse
import re
import string
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import _systems
from _dates import STAMP, machine_timezone, timezone_of
from _frontmatter import Frontmatter
from _notes import Note, git_in, move_files, vault_of
from _paths import resolve
from _shared_catalogs import Catalogs

SYSTEM_ID = "tasks"
OLD_HEADER = re.compile(r"^## Tasks: (.*)$", re.MULTILINE)


HISTORY_LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) · (.*?)→ (.+?) · ")


def with_time(value, history: list[tuple[str, str, str, str]], wanted_status: str | None) -> str | None:
    """
    A date without time (`2026-11-23`) with the time of the history line of that day: the creation line (no status
    before the arrow, else the first one) or the last one that reached `wanted_status` (end). Left as it is when no
    line matches.
    """
    text = str(value or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return value
    lines = [line for line in history if line[0] == text and (wanted_status is None or line[3] == wanted_status)]
    if not lines:
        return value
    if wanted_status is None:
        lines = [line for line in lines if not line[2]] or lines
    day, time = (lines[0] if wanted_status is None else lines[-1])[:2]
    return f"{day}T{time}:00"


def upgrade_tasks(book, zone) -> int:
    """Description, times and modified dates of every task, in the order of the task fields. Returns how many."""
    import tasks as tasks_script

    field = book.field
    count = 0
    for note in book.tasks():
        values = note.frontmatter.to_dict()
        history = [(match.group(1), match.group(2), match.group(3).strip(), match.group(4).strip())
                   for line in book.history_lines(note.path.read_text()) if (match := HISTORY_LINE.match(line))]
        relative = note.path.relative_to(book.root).as_posix()
        committed = (git_in(book.root, "log", "-1", "--format=%aI", "--", relative) or "").strip()
        changed = (datetime.fromisoformat(committed).astimezone(zone) if committed
                   else datetime.fromtimestamp(note.path.stat().st_mtime, zone)).strftime(STAMP)
        status = str(values.get(field("status")) or "")
        updates = {
            field("description"): values.get(field("description")),
            field("created"): with_time(values.get(field("created")), history, None),
            field("end_date"): with_time(values.get(field("end_date")), history, status),
            field("modified"): values.get(field("modified")) or changed,
            field("metadata_modified"): values.get(field("metadata_modified")) or changed,
        }
        ordered = Frontmatter()
        for key in tasks_script.TASK_FIELDS:
            name = field(key)
            if name in updates or name in values:
                ordered.set(name, updates[name] if name in updates else values[name])
        for key, value in values.items():
            if key not in ordered.keys():
                ordered.set(key, value)
        note.frontmatter = ordered
        note.save()
        count += 1
    return count


def add_base_column(path: Path, column: str) -> bool:
    """Adds a column after the file name in every view of a Bases file, if it isn't there yet."""
    if not path.exists():
        return False
    text = path.read_text()
    if f"      - {column}\n" in text:
        return False
    updated = text.replace("      - file.name\n", f"      - file.name\n      - {column}\n")
    path.write_text(updated)
    return updated != text


def drop_local_paths(catalogs: Catalogs, catalog: str, field: str) -> list[str]:
    """
    Removes the local path of each project term. If the folder exists on this machine, its repository fills the
    term's when it has none, and its name becomes an alias when it isn't the term's name: that is how every machine
    recognises the project now (by repository or folder name).
    """
    done = []
    for path in catalogs.terms(catalog):
        note = Note.read(path)
        if field not in note.frontmatter.keys():
            continue
        raw = note.frontmatter.get(field)
        note.frontmatter.remove(field)
        kept = []
        folder = resolve(str(raw)) if raw else None
        if folder and folder.is_dir():
            values, aliases = catalogs.project_values(path.stem, folder,
                                                      str(note.frontmatter.get(catalogs.field("repository")) or ""),
                                                      catalogs.aliases_of(path))
            repository = values[catalogs.field("repository")]
            if repository and not note.frontmatter.get(catalogs.field("repository")):
                note.frontmatter.set(catalogs.field("repository"), repository)
                kept.append(f"repository {repository}")
            if len(aliases) > len(catalogs.aliases_of(path)):
                note.frontmatter.set(catalogs.field("aliases"), aliases)
                kept.append(f"alias {folder.name}")
        elif raw:
            kept.append(f"{raw} not found on this machine")
        note.save()
        done.append(f"projects: {path.stem}: {field} removed" + (f" ({', '.join(kept)})" if kept else ""))
    return done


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
    labels = config.setdefault("labels", {})

    # 1. Labels: the catalog group, and the contacts and projects folders inside the catalogs folder
    for group in ("catalog", "catalog_descriptions"):
        labels[group] = {**locale["labels"][group], **labels.get(group, {})}  # keeps what docs 2.0.0 already added
    catalog_folder = labels["catalog"]["folder"]
    local_path = labels["fields"].pop("local_path", None)  # projects no longer keep a path: it is per machine
    fields = {}
    for key, value in labels["fields"].items():  # the new fields, in the order of the locale
        fields[key] = value
        if key == "id":
            fields.setdefault("description", locale["labels"]["fields"]["description"])
        if key == "created":
            fields.setdefault("modified", locale["labels"]["fields"]["modified"])
            fields.setdefault("metadata_modified", locale["labels"]["fields"]["metadata_modified"])
    labels["fields"] = fields
    options = config.setdefault("options", {})
    shared = timezone_of(instance)  # the one of the other systems of the vault, so they all match
    options.setdefault("timezone", shared.key if shared else machine_timezone())
    zone = ZoneInfo(options["timezone"])
    print(f"{prefix}fields: description, modified and metadata_modified; timezone {options['timezone']}")
    moves, conflicts, old_folders = {}, [], []
    for key in ("contacts", "projects"):
        old = labels["folders"][key]
        if Path(old).parent.as_posix() == catalog_folder:
            print(f"{prefix}{key}: already in {old}")
            continue
        new = f"{catalog_folder}/{Path(old).name}"
        labels["folders"][key] = new
        print(f"{prefix}{key}: {old}/ → {new}/")
        old_folders.append(instance / old)
        for note in sorted((instance / old).glob("*")) if (instance / old).is_dir() else []:
            target = instance / new / note.name
            if target.exists():
                conflicts.append(f"{old}/{note.name} (there is already {new}/{note.name})")
            else:
                moves[note] = target

    # 2. Move the notes, fixing every Markdown link to them in the vault
    vault = vault_of(instance, instance)
    changed = move_files(vault, moves, dry) if moves else []
    print(f"{prefix}notes: {len(moves)} moved; links updated in {len(changed)} notes")
    for conflict in conflicts:
        print(f"{prefix}left as is, merge it by hand: {conflict}")
    attributes = _systems.missing_gitattributes(instance) if (instance / ".git").exists() else []
    if dry:
        if attributes:
            print(f"{prefix}.gitattributes would get: {', '.join(attributes)}")
        print(f"{prefix}tasks would get an empty description, the time of their dates and modified dates")
        if local_path:
            print(f"{prefix}the {local_path} field of the projects would become their repository and an alias")
        print(f"{prefix}the catalog indexes and the tasks section of .claude/CLAUDE.md would be created")
        return
    _systems.write_instance_config(instance, SYSTEM_ID, config)
    if attributes:
        _systems.add_gitattributes(instance)
        print(f".gitattributes: {', '.join(attributes)}")
    for folder in old_folders:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    # 3. Catalog indexes, and the terms without fileClass: their `catalog` field says what they are
    catalogs = Catalogs(instance, labels["catalog"], descriptions=labels["catalog_descriptions"])
    for key in ("contacts", "projects"):
        name = Path(labels["folders"][key]).name
        catalogs.ensure_type(name, labels["catalog_descriptions"].get(name, ""))
        cleaned = 0
        for path in catalogs.terms(name):
            note = Note.read(path)
            if "fileClass" in note.frontmatter.keys():
                note.frontmatter.remove("fileClass")
                note.save()
                cleaned += 1
        if cleaned:
            print(f"{key}: fileClass removed from {cleaned} notes")
    if local_path:
        for line in drop_local_paths(catalogs, Path(labels["folders"]["projects"]).name, local_path):
            print(line)
    for path in catalogs.refresh():
        print(f"catalogs: updated {path}")

    # 4. Tasks: description, times and modified dates; template, Bases view and property types
    import tasks as tasks_script
    book = tasks_script.TaskBook(_systems.Instance(SYSTEM_ID, instance, config))
    print(f"tasks: {upgrade_tasks(book, zone)} with description, times and modified dates "
          "(write the descriptions with the user: tasks.py check lists the missing ones)")
    book.template_note().save()
    print("template: rewritten with the new fields")
    if add_base_column(instance / f"{labels['names']['tasks_base']}.base", labels["fields"]["description"]):
        print("base: description column added")
    book.merge_property_types()

    # 5. The tasks section of .claude/CLAUDE.md
    rules = instance / _systems.INSTANCE_RULES_FILE
    text = rules.read_text() if rules.exists() else ""
    header = OLD_HEADER.search(text)
    variables = {**_systems.template_vars(labels, config.get("options", {})), "name": manifest.name,
                 "system": SYSTEM_ID, "language": config.get("language", "en"),
                 "description": header.group(1).strip() if header else manifest.name}
    body = string.Template(manifest.template("CLAUDE.md")).safe_substitute(variables)
    rules.write_text(_systems.upsert_section(text, SYSTEM_ID, body))
    print("rules: the tasks section of .claude/CLAUDE.md describes the catalogs")

    # 6. Every task as it is now is the reviewed version (later edits by hand are reviewed)
    book.check(accept=True)


if __name__ == "__main__":
    main()
