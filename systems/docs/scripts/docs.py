#!/usr/bin/env python3
"""
Notes of the docs system: atomic notes with fixed metadata, grouped in folders that have an index each, plus the
shared catalogs their fields point to. Creates notes and groups, keeps their dates and indexes up to date, moves
notes without breaking links, searches the metadata and checks that everything is consistent.

Copilot runs it from the docs skills and the plugin hooks. Standard library only.

Usage (every command accepts --path INSTANCE; without it, the registered docs instance if there is only one):
  docs.py init                                create the docs folder, its root index and the catalogs of
                                              catalog_fields (post_install and configure run it)
  docs.py new --title T --group G --description D [--type X] [--field FIELD=VALUE]... [--source S]...
              [--alias A]... [--body-file FILE] [--create-missing] [--json]
                                              create a note with its metadata in group G and update the group index
  docs.py group-new --name N --parent G --description D
                                              create a group (folder and index) inside G
  docs.py set REF FIELD=VALUE... [--create-missing]
                                              change metadata (lists comma separated, empty removes the field)
  docs.py touch REF... [--metadata]           record a change: modified if the body changed, metadata_modified if the
                                              metadata changed, with the date of the file (compared with the last
                                              version the scripts wrote, or git HEAD). Also for catalog terms
  docs.py move REF --to G [--name NEW]        move or rename a note, fixing every link to it and both indexes
  docs.py group-move G [--to PARENT] [--name NEW] [--dry-run]
                                              move or rename a group with everything inside; ids stay, links and
                                              indexes are fixed
  docs.py group-merge G --into OTHER [--dry-run]
                                              move the notes, files and subgroups of G into OTHER and remove G
  docs.py group-remove G [--dry-run]          remove an empty group (only its index left)
  docs.py index [G] [--all] [--dry-run]       regenerate the index of a group (or of every group and the catalogs)
  docs.py find TEXT [--field F] [--group G] [--json]
                                              search the metadata of the notes (not their body)
  docs.py check [--summary] [--accept]        report what is wrong or changed outside the scripts; prints nothing
                                              when all is right. --accept takes the current files as the baseline
  docs.py changes [REF...]                    what changed in the notes edited outside the scripts (by the user in
                                              Obsidian, or by Copilot before touching them): a diff against the last
                                              version the scripts wrote, so the note doesn't have to be read whole
  docs.py context --cwd DIR                   session context: one line when check finds something, and how many
                                              notes the code project of DIR has (by its repo or folder name)
  docs.py hook post-edit | hook stop          plugin hooks: remember the notes Copilot edits and touch the ones it
                                              didn't touch itself when the turn ends

REF is a note, index or catalog term: a path (absolute, or relative to the docs folder), an id or a file name.
G is a group: a folder (relative to the docs folder), a group id (docs_g_0003) or a unique group name.
"""

import os
import sys

# The shared modules (_frontmatter, _notes, _systems...) live in ~/.copilot/scripts-tools/tools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
import subprocess
from pathlib import Path

import _style as style
from _frontmatter import Frontmatter, FrontmatterError, split_note
from _dates import now_stamp
from _notes import (
    ChangeTracker, Note, NoteError, changed_parts, find_notes, linked_names, markdown_table, merge_property_types,
    move_files, read_block, relative_target, remember_edit, rewrite_links, safe_filename, same_file, table_rows,
    take_edits, update_index_note, within,
)
from _paths import resolve, to_stored_path
from _shared_catalogs import CatalogError, Catalogs, catalog_announcer, catalogs_for, missing_project_line
from _systems import Instance, Registry, SystemsError, load_instance, read_instance_config

SYSTEM_ID = "docs"
INDEX_PREFIX = "index_"
GROUP_ID = re.compile(r"^docs_g_(\d{4,})$")
NOTE_ID = re.compile(r"^docs_n_(\d{4,})$")
INDEX_FILE = re.compile(r"^index_(docs_g_\d{4,})\.md$")
BLOCK = "docs:index"
# Canonical fields of a note, in the order they are written; the catalog fields go after `type`
NOTE_HEAD = ("id", "group_id", "group", "description", "type")
NOTE_TAIL = ("aliases", "sources", "created", "modified", "metadata_modified")
LIST_FIELDS = {"aliases", "sources"}
MANAGED_FIELDS = {"id", "group_id", "group", "created", "modified", "metadata_modified"}
DATE_FIELDS = ("created", "modified", "metadata_modified")
REQUIRED_FIELDS = ("id", "group_id", "description", "created", "modified")
INDEX_FIELDS = ("id", "group", "path", "description", "parent_id", "parent", "content", "subgroups", "created", "modified")


class DocsError(Exception):
    """A docs operation can't be done with the data given (unknown note or group, invalid value...)."""


def now(vault: Path) -> str:
    """The current time in the vault's time zone, as written in the notes."""
    return now_stamp(vault)


def split_list(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def is_index(path: Path) -> bool:
    return bool(INDEX_FILE.match(path.name))


# --- The docs vault ---------------------------------------------------------------------------------

class DocsVault:
    """A docs instance: the vault root, its docs folder, its labels and the operations on its notes and groups."""

    def __init__(self, instance: Instance):
        self.instance = instance
        self.root = instance.path
        self.docs = self.root / instance.label("folders", "docs")
        self._catalogs: Catalogs | None = None
        self.tracker = ChangeTracker(self.root)

    # Labels

    def field(self, key: str) -> str:
        return self.instance.label("fields", key)

    def text(self, key: str) -> str:
        return self.instance.label("texts", key)

    def heading(self, key: str) -> str:
        return self.instance.label("headings", key)

    @property
    def catalog_fields(self) -> dict:
        return self.instance.options.get("catalog_fields") or {}

    @property
    def catalogs(self) -> Catalogs:
        if self._catalogs is None:
            self._catalogs = catalogs_for(self.instance, self.record)
        return self._catalogs

    def canonical(self, name: str) -> str:
        """The canonical key of a field given by its label or its canonical name; other names stay as they are."""
        labels = self.instance.config.get("labels", {}).get("fields", {})
        for key, label in labels.items():
            if name in (key, label):
                return key
        return name

    def label_of(self, key: str) -> str:
        labels = self.instance.config.get("labels", {}).get("fields", {})
        return labels.get(key, key)

    # Groups

    def group_folders(self) -> list[Path]:
        """The docs folder and every folder inside it, without hidden ones."""
        if not self.docs.is_dir():
            return []
        found = [self.docs] + [path for path in sorted(self.docs.rglob("*")) if path.is_dir()
                               and not any(part.startswith(".") for part in path.relative_to(self.docs).parts)]
        return found

    def index_of(self, folder: Path) -> Path | None:
        found = sorted(path for path in folder.glob(f"{INDEX_PREFIX}docs_g_*.md") if is_index(path))
        return found[0] if found else None

    def group_id_of(self, folder: Path) -> str | None:
        index = self.index_of(folder)
        return INDEX_FILE.match(index.name).group(1) if index else None

    def group_name(self, folder: Path) -> str:
        return self.text("root_group") if folder.resolve() == self.docs.resolve() else folder.name

    def parent_folder(self, folder: Path) -> Path | None:
        return None if folder.resolve() == self.docs.resolve() else folder.parent

    def subfolders(self, folder: Path) -> list[Path]:
        return sorted(path for path in folder.iterdir() if path.is_dir() and not path.name.startswith("."))

    def resolve_group(self, ref: str) -> Path:
        """A group folder by path (absolute or relative to the docs folder), group id or unique name."""
        ref = ref.strip()
        if ref in ("", ".", "/", self.text("root_group")):
            return self.docs
        for candidate in (resolve(ref), self.docs / ref):
            if candidate.is_dir() and within(candidate, self.docs):
                return candidate
        folders = self.group_folders()
        by_id = [folder for folder in folders if self.group_id_of(folder) == ref]
        if by_id:
            return by_id[0]
        by_name = [folder for folder in folders if folder.name.lower() == ref.lower()]
        if len(by_name) == 1:
            return by_name[0]
        if by_name:
            raise DocsError(f"'{ref}' matches several groups: "
                            + ", ".join(folder.relative_to(self.docs).as_posix() for folder in by_name))
        raise DocsError(f"no group matches '{ref}'")

    # Notes

    def notes(self, folder: Path | None = None, recursive: bool = True) -> list[Path]:
        """Notes of the docs folder (or of a group), without the indexes."""
        return [path for path in find_notes(folder or self.docs, recursive) if not is_index(path)]

    def indexes(self) -> list[Path]:
        return [index for folder in self.group_folders() if (index := self.index_of(folder))]

    def catalog_files(self) -> list[Path]:
        """Terms and indexes of the shared catalogs (none if the instance has no catalog labels)."""
        try:
            return self.catalogs.tracked()
        except CatalogError:
            return []

    def in_catalogs(self, path: Path) -> bool:
        try:
            return within(path, self.catalogs.root)
        except CatalogError:
            return False

    def other_files(self, folder: Path) -> list[Path]:
        return sorted(path for path in folder.iterdir()
                      if path.is_file() and path.suffix != ".md" and not path.name.startswith("."))

    def find(self, ref: str) -> Path:
        """A note or index by path, id or file name (exact first, then a unique partial match)."""
        ref = ref.strip()
        for candidate in (resolve(ref), self.docs / ref, self.root / ref):
            if candidate.is_file() and candidate.suffix == ".md":
                return candidate
        everything = self.notes() + self.indexes() + self.catalog_files()
        wanted = ref.lower().removesuffix(".md")
        exact = [path for path in everything if wanted in (path.stem.lower(), str(self.meta(path).get(self.field("id")) or "").lower())]
        if len(exact) == 1:
            return exact[0]
        partial = [path for path in everything if wanted in path.stem.lower()]
        if len(partial) == 1:
            return partial[0]
        if not exact and not partial:
            raise DocsError(f"no note matches '{ref}'")
        matches = exact or partial
        raise DocsError(f"'{ref}' matches several notes: {', '.join(self.rel(path) for path in matches)}")

    def meta(self, path: Path) -> Frontmatter:
        try:
            return split_note(path.read_text())[0]
        except (OSError, FrontmatterError):
            return Frontmatter()

    def rel(self, path: Path) -> str:
        return path.relative_to(self.docs).as_posix() if within(path, self.docs) else path.relative_to(self.root).as_posix()

    def next_id(self, pattern: re.Pattern, values: list[str], prefix: str) -> str:
        numbers = [int(match.group(1)) for value in values if (match := pattern.match(value))]
        return f"{prefix}{max(numbers, default=0 if prefix == 'docs_n_' else -1) + 1:04d}"

    def next_note_id(self) -> str:
        return self.next_id(NOTE_ID, [str(self.meta(path).get(self.field("id")) or "") for path in self.notes()], "docs_n_")

    def next_group_id(self) -> str:
        return self.next_id(GROUP_ID, [INDEX_FILE.match(path.name).group(1) for path in self.indexes()], "docs_g_")

    # Values

    def check_type(self, value: str) -> None:
        allowed = self.instance.options.get("note_types") or []
        if value and allowed and value not in allowed:
            raise DocsError(f"'{value}' is not a valid {self.field('type')}. Options: {', '.join(allowed)}")

    def catalog_links(self, field_name: str, items: list[str], create_missing: bool) -> list[str]:
        """`[[term]]` links for a catalog field. A term that doesn't exist is created only with `create_missing`."""
        catalog = self.catalog_fields[field_name]
        links = []
        for item in items:
            name = (linked_names(item) or [item])[0].strip()
            term = self.catalogs.resolve(catalog, name)  # an alias gives its term
            if term is None:
                if not create_missing:
                    existing = ", ".join(self.catalogs.term_names(catalog)) or "none yet"
                    raise DocsError(f"'{name}' is not in the catalog {catalog} (terms: {existing}). "
                                    "Add it with --create-missing or notes.py catalog add")
                term = self.catalogs.add_term(catalog, name)
            links.append(f"[[{term.stem}]]")
        return links

    # Creating

    def create_note(self, title: str, group: Path, description: str, note_type: str = "", fields: dict | None = None,
                    sources: list[str] = (), aliases: list[str] = (), body: str = "",
                    create_missing: bool = False) -> Path:
        """Creates a note with all its metadata in a group and updates the group index. Validates everything first."""
        if not description.strip():
            raise DocsError(f"a note needs a {self.field('description')}: it is what the index shows")
        self.check_type(note_type)
        path = group / f"{safe_filename(title)}.md"
        if path.exists():
            raise DocsError(f"{self.rel(path)} already exists: extend it or pick another title")
        group_id = self.group_id_of(group) or self.refresh_index(group) and self.group_id_of(group)
        catalog_values = {}
        for name, raw in (fields or {}).items():
            if name not in self.catalog_fields:
                raise DocsError(f"{name} is not a catalog field. Catalog fields: {', '.join(self.catalog_fields) or 'none'}")
            catalog_values[name] = self.catalog_links(name, split_list(raw), create_missing)
        stamp = now(self.root)
        values = {
            "id": self.next_note_id(), "group_id": group_id, "group": self.group_name(group),
            "description": description.strip(), "type": note_type or None,
        }
        frontmatter = Frontmatter()
        for key in NOTE_HEAD:
            frontmatter.set(self.field(key), values[key])
        for name in self.catalog_fields:
            frontmatter.set(name, catalog_values.get(name, []))
        tail = {"aliases": list(aliases), "sources": list(sources), "created": stamp, "modified": stamp,
                "metadata_modified": stamp}
        for key in NOTE_TAIL:
            frontmatter.set(self.field(key), tail[key])
        content = f"# {title}\n\n{body.strip()}\n" if body.strip() else f"# {title}\n\n"
        Note(path, frontmatter, content).save()
        self.refresh_index(group)
        self.record([path, self.index_of(group)])
        return path

    def create_group(self, name: str, parent: Path, description: str) -> Path:
        if not description.strip():
            raise DocsError(f"a group needs a {self.field('description')}: it is what the parent index shows")
        folder = parent / safe_filename(name)
        if folder.exists():
            raise DocsError(f"{self.rel(folder)} already exists")
        folder.mkdir(parents=True)
        self.refresh_index(folder, description=description.strip())
        self.refresh_index(parent)
        self.record([self.index_of(folder), self.index_of(parent)])
        return folder

    # Indexes

    def refresh_index(self, folder: Path, description: str = "", dry_run: bool = False) -> bool:
        """
        Generates the index of a group: its metadata (content and subgroups included) and the tables of its groups,
        notes and other files, with the description of each one. The introduction written by hand stays. The
        descriptions of the other files are kept from the current table. Returns whether the index changed.
        """
        index = self.index_of(folder)
        group_id = self.group_id_of(folder) if index else self.next_group_id()
        path = index or folder / f"{INDEX_PREFIX}{group_id}.md"
        parent = self.parent_folder(folder)
        notes = self.notes(folder, recursive=False)
        others = self.other_files(folder)
        subgroups = self.subfolders(folder)
        old_block = read_block(Note.read(path).body, BLOCK) if index else None
        kept = {row[0].strip("`"): row[1] for row in table_rows(old_block or "") if len(row) >= 2}
        no_description = self.text("no_description")
        sections = []
        if subgroups:
            rows = []
            for sub in subgroups:
                sub_index = self.index_of(sub)
                sub_description = str(self.meta(sub_index).get(self.field("description")) or "") if sub_index else ""
                target = relative_target(sub_index, path) if sub_index else relative_target(sub, path)
                rows.append([f"[{sub.name}]({target})", sub_description or no_description])
            sections.append(f"## {self.heading('groups')}\n\n"
                            + markdown_table([self.text("group_column"), self.text("description_column")], rows))
        if notes:
            rows = [[f"[{note.stem}]({relative_target(note, path)})",
                     str(self.meta(note).get(self.field("description")) or "") or no_description] for note in notes]
            sections.append(f"## {self.heading('notes')}\n\n"
                            + markdown_table([self.text("note_column"), self.text("description_column")], rows))
        if others:
            rows = [[f"`{other.name}`", kept.get(other.name, no_description)] for other in others]
            sections.append(f"## {self.heading('files')}\n\n"
                            + markdown_table([self.text("file_column"), self.text("description_column")], rows))
        block = "\n\n".join(sections) or no_description
        values = {
            self.field("id"): group_id,
            self.field("group"): self.group_name(folder),
            self.field("path"): folder.relative_to(self.root).as_posix(),
            self.field("parent_id"): self.group_id_of(parent) if parent else None,
            self.field("parent"): self.group_name(parent) if parent else None,
            self.field("content"): [item.name for item in notes + others],
            self.field("subgroups"): [sub.name for sub in subgroups],
        }
        if not index or description:
            values = {**{key: values[key] for key in list(values)[:3]}, self.field("description"): description or None,
                      **{key: values[key] for key in list(values)[3:]}}
        changed = update_index_note(path, values, self.group_name(folder), "", BLOCK, block, self.field("modified"),
                                    self.field("created"), now(self.root), dry_run)
        if changed and not dry_run:
            self.record([path])
        return changed

    def refresh_all(self, dry_run: bool = False) -> list[str]:
        """
        Every group index. The missing ones are created first, from the top down, so the root gets the first id;
        then they are regenerated from the deepest up, so each parent sees the final description of its children.
        """
        changed = []
        folders = sorted(self.group_folders(), key=lambda path: len(path.parts))
        for folder in folders:
            if self.index_of(folder) is None:
                changed.append(f"{self.rel(folder) if folder != self.docs else '.'}/ (new index)")
                if not dry_run:
                    self.refresh_index(folder)
        for folder in reversed(folders):
            index = self.index_of(folder)
            if index and self.refresh_index(folder, dry_run=dry_run) and self.rel(index) not in changed:
                changed.append(self.rel(index))
        if self.catalogs.root.is_dir():
            changed += self.catalogs.refresh(dry_run)
        return changed

    def refresh_around(self, path: Path) -> None:
        """After a note or index changes: the index of its group and, for an index, the one of the parent group."""
        folder = path.parent
        self.refresh_index(folder)
        if is_index(path) and (parent := self.parent_folder(folder)):
            self.refresh_index(parent)

    # Changing notes

    def set_fields(self, path: Path, assignments: dict[str, str], create_missing: bool) -> list[str]:
        """Sets metadata by label or canonical name. Validates every value first. Returns what changed."""
        self.ensure_reviewed([path])
        frontmatter, body = split_note(path.read_text())
        changes = {}
        for name, raw in assignments.items():
            key, raw = self.canonical(name.strip()), raw.strip()
            if key in MANAGED_FIELDS:
                raise DocsError(f"{self.label_of(key)} is managed by the script (new, move, touch): it can't be set")
            if key == "type":
                self.check_type(raw)
                changes[self.field(key)] = raw or None
            elif key in LIST_FIELDS:
                changes[self.field(key)] = split_list(raw)
            elif key in self.catalog_fields:
                changes[key] = self.catalog_links(key, split_list(raw), create_missing)
            elif key == "description" and not raw:
                raise DocsError(f"the {self.field('description')} can't be empty")
            else:
                changes[self.label_of(key)] = raw or None
        for name, value in changes.items():
            if value is None and name not in {self.field("type")}:
                frontmatter.remove(name)
            else:
                frontmatter.set(name, value)
        if not is_index(path):
            frontmatter.set(self.field("metadata_modified"), now(self.root))
        else:
            frontmatter.set(self.field("modified"), now(self.root))
        Note(path, frontmatter, body).save()
        self.refresh_around(path)
        self.record([path])
        return [f"{name} = {value}" for name, value in changes.items()]

    def head_version(self, path: Path) -> str | None:
        """The text of a file in git HEAD, or None if it isn't in a repo or isn't committed."""
        try:
            top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True, timeout=10)
            if top.returncode != 0:
                return None
            relative = path.resolve().relative_to(Path(top.stdout.strip()).resolve()).as_posix()
            shown = subprocess.run(["git", "-C", top.stdout.strip(), "show", f"HEAD:{relative}"],
                                   capture_output=True, text=True, timeout=10)
            return shown.stdout if shown.returncode == 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None

    def touch(self, path: Path, metadata_only: bool = False) -> list[str]:
        """
        Records a change in the dates of a note: `modified` if its body changed, `metadata_modified` if its metadata
        changed. The date is the one of the file, so an edit made by hand keeps the moment it was made. Compares
        with the last version the scripts wrote (or with git HEAD); with neither, the body counts as changed (or
        only the metadata, with `metadata_only`). An index only has `modified`. Updates the indexes around it.
        """
        if self.in_catalogs(path):
            return self.touch_catalog_file(path, metadata_only)
        text = path.read_text()
        frontmatter, body = split_note(text)
        before = self.tracker.baseline(path)
        before = before if before is not None else self.head_version(path)
        body_changed, meta_changed = changed_parts(before, text, {self.field(key) for key in DATE_FIELDS}, metadata_only)
        stamp = self.tracker.edit_date(path)
        done = []
        if is_index(path):
            if body_changed or meta_changed:
                frontmatter.set(self.field("modified"), stamp)
                done.append(self.field("modified"))
        else:
            if body_changed:
                frontmatter.set(self.field("modified"), stamp)
                done.append(self.field("modified"))
            if meta_changed:
                frontmatter.set(self.field("metadata_modified"), stamp)
                done.append(self.field("metadata_modified"))
        if done:
            Note(path, frontmatter, body).save()
        self.refresh_around(path)
        self.record([path])
        return done

    def touch_catalog_file(self, path: Path, metadata_only: bool = False) -> list[str]:
        """A catalog term gets its dates; a catalog index (its description edited by hand) is regenerated."""
        if self.catalogs.is_term(path):
            return self.catalogs.touch_term(path, metadata_only)
        self.record([path])
        if path.parent.resolve() == self.catalogs.root.resolve():
            self.catalogs.refresh_root()
        else:
            self.catalogs.refresh_type(path.parent.name)
            self.catalogs.refresh_root()
        return []

    def move(self, path: Path, group: Path, new_name: str | None = None) -> Path:
        """Moves or renames a note: every link to it is fixed, its group fields change and both indexes update."""
        if is_index(path):
            raise DocsError("an index moves with its group, not on its own")
        target = group / f"{safe_filename(new_name)}.md" if new_name else group / path.name
        if target.resolve() == path.resolve():
            raise DocsError("the note is already there")
        self.ensure_reviewed([path])
        old_group = path.parent
        changed = move_files(self.root, {path: target})
        note = Note.read(target)
        note.frontmatter.set(self.field("group_id"), self.group_id_of(group) or self.refresh_index(group) and self.group_id_of(group))
        note.frontmatter.set(self.field("group"), self.group_name(group))
        note.frontmatter.set(self.field("metadata_modified"), now(self.root))
        note.save()
        self.refresh_index(old_group)
        if group.resolve() != old_group.resolve():
            self.refresh_index(group)
        self.record([target, *[self.relocated(note_path, path, target) for note_path in changed]])
        return target

    @staticmethod
    def relocated(note_path: Path, old: Path, new: Path) -> Path:
        return new if note_path.resolve() == old.resolve() else note_path

    # Changing groups

    def group_files(self, folder: Path) -> list[Path]:
        """Every file of a group and its subgroups (notes, indexes and other files), without hidden ones."""
        return sorted(path for path in folder.rglob("*") if path.is_file()
                      and not any(part.startswith(".") for part in path.relative_to(folder).parts))

    def check_movable(self, folder: Path) -> None:
        if folder.resolve() == self.docs.resolve():
            raise DocsError("the root group can't be moved, merged or removed")

    def remove_empty_folders(self, folder: Path) -> list[str]:
        """Removes a folder tree left empty after a move. Returns what couldn't be removed (it still has files)."""
        left = []
        for path in sorted([folder, *[sub for sub in folder.rglob("*") if sub.is_dir()]], key=lambda p: -len(p.parts)):
            if path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    left.append(path.relative_to(self.root).as_posix())
        return left

    def regroup(self, notes: list[Path], folder: Path) -> list[Path]:
        """Sets the group fields of notes that now live in `folder`. Returns the notes that changed."""
        group_id, name = self.group_id_of(folder), self.group_name(folder)
        changed = []
        for path in notes:
            note = Note.read(path)
            if (note.frontmatter.get(self.field("group_id")), note.frontmatter.get(self.field("group"))) == (group_id, name):
                continue
            note.frontmatter.set(self.field("group_id"), group_id)
            note.frontmatter.set(self.field("group"), name)
            note.frontmatter.set(self.field("metadata_modified"), now(self.root))
            note.save()
            changed.append(path)
        return changed

    def refresh_tree(self, *folders: Path) -> None:
        """Regenerates the indexes of some groups and of every group inside them, from the deepest up."""
        tree = {path.resolve(): path for folder in folders if folder.is_dir()
                for path in [folder] + [sub for sub in self.group_folders() if within(sub, folder)]}
        for folder in sorted(tree.values(), key=lambda path: -len(path.parts)):
            self.refresh_index(folder)

    def group_move(self, folder: Path, parent: Path, new_name: str | None = None, dry_run: bool = False) -> dict:
        """
        Moves or renames a group with everything inside it. Its id and the ids of its subgroups stay (they are in
        the index file names); every link in the vault is fixed; the group fields of its notes, the paths and
        parents of its indexes and the indexes of the old and new parent are updated.
        """
        self.check_movable(folder)
        target = parent / (safe_filename(new_name) if new_name else folder.name)
        if within(parent, folder):
            raise DocsError("a group can't be moved inside itself")
        case_only = same_file(folder, target) and folder.name != target.name  # disk that ignores case
        if target.exists() and not case_only:
            raise DocsError(f"{self.rel(target)} already exists")
        self.ensure_reviewed(self.group_files(folder))
        moves = {path: target / path.relative_to(folder) for path in self.group_files(folder)}
        relinked = move_files(self.root, moves, dry_run)
        if case_only and not dry_run:
            step = folder.with_name(f".{folder.name}.renaming")
            folder.rename(step)
            step.rename(target)
        result = {"to": self.rel(target), "files": len(moves),
                  "relinked": sorted({self.rel(path) for path in relinked if path not in moves})}
        if dry_run:
            return result
        old_parent = folder.parent
        result["left"] = self.remove_empty_folders(folder)
        self.regroup(self.notes(target, recursive=False), target)
        self.refresh_tree(target)
        self.refresh_index(old_parent)
        if parent.resolve() != old_parent.resolve():
            self.refresh_index(parent)
        self.record(self.group_files(target) + [path for path in relinked if path.exists()])
        return result

    def group_merge(self, folder: Path, into: Path, dry_run: bool = False) -> dict:
        """
        Moves every note, file and subgroup of a group into another one and removes the emptied group. Links to
        the removed index point to the index of `into` afterwards. Name clashes stop it before anything changes.
        """
        self.check_movable(folder)
        if within(into, folder):
            raise DocsError("a group can't be merged into one of its own subgroups")
        self.ensure_reviewed(self.group_files(folder))
        index = self.index_of(folder)
        moves = {path: into / path.relative_to(folder) for path in self.group_files(folder) if path != index}
        clashes = [self.rel(new) for new in moves.values() if new.exists()]
        if clashes:
            raise DocsError(f"these already exist in {self.rel(into)}: {', '.join(clashes)}. Rename them first")
        direct_notes = [into / path.name for path in self.notes(folder, recursive=False)]
        relinked = move_files(self.root, moves, dry_run)
        into_index = self.index_of(into)
        redirected = []
        if index and into_index:
            for note in find_notes(self.root):
                if note.resolve() == index.resolve():
                    continue
                text = note.read_text()
                updated = rewrite_links(text, note.resolve(), note.resolve(), {index.resolve(): into_index.resolve()})
                if updated != text:
                    redirected.append(note)
                    if not dry_run:
                        note.write_text(updated)
        result = {"into": self.rel(into), "files": len(moves),
                  "relinked": sorted({self.rel(path) for path in relinked + redirected
                                      if path not in moves and path != index})}
        if dry_run:
            return result
        if index:
            index.unlink()
        old_parent = folder.parent
        result["left"] = self.remove_empty_folders(folder)
        self.regroup([path for path in direct_notes if path.exists()], into)
        self.refresh_tree(into)
        self.refresh_index(old_parent)
        self.record(self.group_files(into) + [path for path in relinked + redirected if path.exists()])
        return result

    def group_remove(self, folder: Path, dry_run: bool = False) -> dict:
        """Removes an empty group (only its index left) and updates its parent's index. Lists the notes that link
        to the removed index, so they can be fixed."""
        self.check_movable(folder)
        index = self.index_of(folder)
        rest = [self.rel(path) for path in self.group_files(folder) if path != index]
        if rest:
            raise DocsError(f"the group isn't empty: {', '.join(rest)}. Move its notes first, or merge it")
        linking = []
        parent_index = self.index_of(folder.parent)
        if index:
            for note in find_notes(self.root):
                if note.resolve() in (index.resolve(), parent_index and parent_index.resolve()):
                    continue  # the parent index is regenerated
                if note.read_text() != rewrite_links(
                        note.read_text(), note.resolve(), note.resolve(), {index.resolve(): (self.docs / "_").resolve()}):
                    linking.append(self.rel(note))
        result = {"removed": self.rel(folder), "linking": linking}
        if dry_run:
            return result
        if index:
            index.unlink()
        result["left"] = self.remove_empty_folders(folder)
        self.refresh_index(folder.parent)
        return result

    # Searching

    def search(self, text: str, field_name: str | None = None, group: Path | None = None) -> list[dict]:
        """Notes whose metadata (or file name) contains `text`, without reading their body."""
        wanted = text.lower()
        keys = ([field_name] if field_name else
                [self.field(key) for key in ("description", "group", "type", "aliases", "sources")] + list(self.catalog_fields))
        results = []
        for path in self.notes(group or self.docs):
            meta = self.meta(path)
            haystack = [path.stem] if not field_name else []
            for key in keys:
                value = meta.get(key)
                haystack += [str(item) for item in value] if isinstance(value, list) else [str(value or "")]
            if any(wanted in item.lower() for item in haystack):
                results.append({"path": self.rel(path), "description": str(meta.get(self.field("description")) or ""),
                                "type": meta.get(self.field("type"))})
        return results

    # Checking

    def record(self, paths: list) -> None:
        """Records the version the scripts just wrote as reviewed, so check doesn't report it as edited outside."""
        self.tracker.record(paths)

    def ensure_reviewed(self, paths: list[Path]) -> None:
        """Refuses to write notes edited outside the scripts and not reviewed yet: their change would go unseen."""
        pending = self.tracker.unreviewed(paths)
        if pending:
            raise DocsError(f"{', '.join(self.rel(path) for path in pending)}: changed outside the scripts and not "
                            "reviewed yet. Look at the change (docs.py changes), then touch it, before changing it")

    def changed_paths(self, accept: bool = False) -> list[Path]:
        """Notes, indexes and catalog files edited after the scripts last wrote them."""
        return self.tracker.changed(self.notes() + self.indexes() + self.catalog_files(), accept)

    def diff(self, path: Path) -> str | None:
        return self.tracker.diff(path)

    def problems(self, accept: bool = False) -> list[str]:
        """Everything that is wrong or changed outside the scripts. Empty when all is right."""
        found = []
        if not self.docs.is_dir():
            return [f"the docs folder {self.rel(self.docs)} doesn't exist: run docs.py init"]
        ids: dict[str, list[str]] = {}
        allowed_types = self.instance.options.get("note_types") or []
        for folder in self.group_folders():
            index = self.index_of(folder)
            if index is None:
                found.append(f"{self.rel(folder) if folder != self.docs else '.'}/: no index (run docs.py index --all)")
            elif not self.meta(index).get(self.field("description")):
                found.append(f"{self.rel(index)}: no {self.field('description')}")
        for path in self.notes():
            meta = self.meta(path)
            missing = [self.field(key) for key in REQUIRED_FIELDS if not meta.get(self.field(key))]
            if missing:
                found.append(f"{self.rel(path)}: missing {', '.join(missing)}")
            note_id = str(meta.get(self.field("id")) or "")
            if note_id:
                ids.setdefault(note_id, []).append(self.rel(path))
            group_id = self.group_id_of(path.parent)
            if meta.get(self.field("group_id")) and meta.get(self.field("group_id")) != group_id:
                found.append(f"{self.rel(path)}: {self.field('group_id')} is {meta.get(self.field('group_id'))}, "
                             f"but its folder is {group_id} (move it with docs.py move)")
            note_type = meta.get(self.field("type"))
            if note_type and allowed_types and note_type not in allowed_types:
                found.append(f"{self.rel(path)}: {self.field('type')} '{note_type}' is not one of {', '.join(allowed_types)}")
            for name, catalog in self.catalog_fields.items():
                try:
                    unknown = self.catalogs.check_values(catalog, meta.get_list(name))
                except CatalogError:
                    unknown = [f"(catalog {catalog} doesn't exist)"]
                if unknown:
                    found.append(f"{self.rel(path)}: {name} not in the catalog {catalog}: {', '.join(unknown)}")
        found += [f"id {note_id} is repeated in: {', '.join(paths)}" for note_id, paths in ids.items() if len(paths) > 1]
        found += self.changed_outside(accept)
        stale = [path for path in self.refresh_all(dry_run=True) if "new index" not in path]
        found += [f"index out of date: {path} (run docs.py index --all)" for path in stale]
        try:
            found += [problem for problem in self.catalogs.problems() if not problem.startswith("catalog out of date")]
        except CatalogError as error:
            found.append(str(error))
        return found

    def changed_outside(self, accept: bool) -> list[str]:
        """Notes and indexes edited outside the scripts (by hand, or by Copilot before touching them)."""
        return [f"{self.rel(path)}: changed outside the scripts; review the change with docs.py changes, then touch it"
                for path in self.changed_paths(accept)]

    # Initial structure

    def init(self) -> list[str]:
        """Docs folder, root index, the catalogs of catalog_fields and the property types for Obsidian. Idempotent."""
        done = []
        if not self.docs.is_dir():
            self.docs.mkdir(parents=True)
            done.append(f"created {self.docs.relative_to(self.root).as_posix()}/")
        if self.index_of(self.docs) is None:
            self.refresh_index(self.docs, description=self.text("root_description"))
            done.append(f"created {self.index_of(self.docs).relative_to(self.root).as_posix()}")
        descriptions = self.instance.config.get("labels", {}).get("catalog_descriptions", {})
        for catalog in dict.fromkeys(self.catalog_fields.values()):
            if self.catalogs.ensure_type(catalog, descriptions.get(catalog, "")):
                done.append(f"created the catalog {catalog}")
        if self.catalogs.root.is_dir() and self.catalogs.refresh_root():
            done.append(f"updated {self.catalogs.index_path().relative_to(self.root).as_posix()}")
        if self.merge_property_types():
            done.append("added the property types to .obsidian/types.json")
        return done

    def project_line(self, cwd: Path) -> str:
        """
        For the session context: how many notes the code project of `cwd` has (notes that link its catalog term),
        or, if it has no term, the offer to create it. Empty outside a project or without catalogs.
        """
        try:
            catalogs = self.catalogs
            project = catalogs.current_project(cwd)
        except CatalogError:
            return ""
        if project is None:
            return ""
        if project.term is None:
            if catalog_announcer(self.root) != SYSTEM_ID:
                return ""
            hint = (f'notes.py catalog add {catalogs.labels["projects"]} "<name>" --from '
                    f'{to_stored_path(project.folder)} --description "<what it is>"')
            return missing_project_line(catalogs, project, hint)
        notes = catalogs.linking(self.notes(), project.term)
        if not notes:
            return ""
        return (f"Docs notes of the current project ({project.term.stem}): {len(notes)}. List them when they can "
                f"help: notes.py meta {to_stored_path(self.docs)} --recursive --term \"{project.term.stem}\" "
                f"--fields {self.field('description')},{self.field('type')}")

    def merge_property_types(self) -> bool:
        """Property types for Obsidian (.obsidian/types.json): dates with time and lists. Existing types stay, except
        a date that becomes a date with time (see _notes.merge_property_types)."""
        wanted = {self.field(key): "datetime" for key in DATE_FIELDS}
        wanted.update({self.field(key): "multitext" for key in ("aliases", "sources", "content", "subgroups")})
        wanted.update({name: "multitext" for name in self.catalog_fields})
        return merge_property_types(self.root, wanted)


# --- Hooks -----------------------------------------------------------------------------------------

def registered_vaults() -> list[DocsVault]:
    vaults = []
    for registered in Registry().instances(SYSTEM_ID):
        config = read_instance_config(registered.resolved(), SYSTEM_ID)
        if config and config.get("labels", {}).get("folders", {}).get("docs"):
            vaults.append(DocsVault(Instance(SYSTEM_ID, registered.resolved(), config)))
    return vaults


def hook_post_edit(data: dict) -> None:
    """PostToolUse (Edit/Write): remembers a docs note Copilot edited, to touch it at the end of the turn if needed."""
    vaults = registered_vaults()
    remember_edit(SYSTEM_ID, data, lambda path: any(within(path, vault.docs) or vault.in_catalogs(path)
                                                    for vault in vaults))


def hook_stop(data: dict) -> None:
    """Stop: touches the notes Copilot edited during the turn and didn't touch itself (their file changed after)."""
    paths = take_edits(SYSTEM_ID, data)
    for vault in registered_vaults() if paths else []:
        for path in paths:
            if not (within(path, vault.docs) or vault.in_catalogs(path)):
                continue
            if vault.tracker.is_recorded(path):
                continue  # already touched after the last edit
            vault.touch(path)


# --- Commands --------------------------------------------------------------------------------------

def output(data, as_json: bool, printer) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        printer()


def parse_pairs(pairs: list[str]) -> dict[str, str]:
    values = {}
    for pair in pairs:
        key, separator, value = pair.partition("=")
        if not separator or not key.strip():
            raise DocsError(f"'{pair}' is not in FIELD=VALUE format")
        values[key.strip()] = value
    return values


def run(args: argparse.Namespace) -> None:
    command = args.command
    if command == "hook":
        try:
            data = json.loads(sys.stdin.read() or "{}")
            (hook_post_edit if args.event == "post-edit" else hook_stop)(data)
        except Exception as error:  # noqa: BLE001 - a hook must never break the session
            print(f"docs hook {args.event} failed: {error}", file=sys.stderr)
        return
    vault = DocsVault(load_instance(SYSTEM_ID, args.path))
    if command == "init":
        for line in vault.init():
            print(style.success(line))
    elif command == "new":
        body = resolve(args.body_file).read_text() if args.body_file else ""
        path = vault.create_note(args.title, vault.resolve_group(args.group), args.description, args.type or "",
                                 parse_pairs(args.field), args.source, args.alias, body, args.create_missing)
        meta = vault.meta(path)
        output({"path": str(path), "id": meta.get(vault.field("id"))}, args.json,
               lambda: print(style.success(f"created {to_stored_path(path)} ({meta.get(vault.field('id'))})")))
    elif command == "group-new":
        folder = vault.create_group(args.name, vault.resolve_group(args.parent), args.description)
        print(style.success(f"created {vault.rel(folder)}/ with {vault.index_of(folder).name}"))
    elif command == "set":
        path = vault.find(args.ref)
        for change in vault.set_fields(path, parse_pairs(args.assignments), args.create_missing):
            print(style.success(f"{vault.rel(path)}: {change}"))
    elif command == "touch":
        for ref in args.refs:
            path = vault.find(ref)
            done = vault.touch(path, args.metadata)
            print(style.success(f"{vault.rel(path)}: {', '.join(done)} updated") if done
                  else style.muted(f"{vault.rel(path)}: no change"))
    elif command in ("group-move", "group-merge", "group-remove"):
        folder = vault.resolve_group(args.group)
        if command == "group-move":
            result = vault.group_move(folder, vault.resolve_group(args.to) if args.to else folder.parent, args.name,
                                      args.dry_run)
            summary = f"{vault.rel(folder)} -> {result['to']} ({result['files']} files)"
        elif command == "group-merge":
            result = vault.group_merge(folder, vault.resolve_group(args.into), args.dry_run)
            summary = f"{vault.rel(folder)} merged into {result['into']} ({result['files']} files)"
        else:
            result = vault.group_remove(folder, args.dry_run)
            summary = f"removed {result['removed']}"
        print((style.muted("dry run: ") if args.dry_run else "") + style.success(summary))
        for note in result.get("relinked", []):
            print(f"  links fixed in {note}")
        for note in result.get("linking", []):
            print(style.error(f"  {note} links to the removed index: fix that link"))
        for folder_left in result.get("left", []):
            print(style.error(f"  {folder_left} still has hidden files: it wasn't removed"))
    elif command == "move":
        path = vault.move(vault.find(args.ref), vault.resolve_group(args.to), args.name)
        print(style.success(f"moved to {vault.rel(path)}"))
    elif command == "index":
        if args.all:
            changed = vault.refresh_all(args.dry_run)
        else:
            folder = vault.resolve_group(args.group or ".")
            changed = [vault.rel(folder)] if vault.refresh_index(folder, dry_run=args.dry_run) else []
        prefix = "[dry run] would update" if args.dry_run else "updated"
        print("\n".join(f"{prefix} {path}" for path in changed) or style.muted("indexes already up to date"))
    elif command == "find":
        results = vault.search(args.text, args.field, vault.resolve_group(args.group) if args.group else None)
        output(results, args.json, lambda: print("\n".join(
            f"  {item['path']}: {item['description'] or '-'}" for item in results) or style.muted("  no notes match")))
    elif command == "check":
        found = vault.problems(args.accept)
        if args.summary:
            if found:
                print(f"docs check: {len(found)} things to review in {to_stored_path(vault.root)} "
                      "(run docs.py check and offer to fix them).")
        elif found:
            print("\n".join(found))
    elif command == "changes":
        paths = [vault.find(ref) for ref in args.refs] if args.refs else vault.changed_paths()
        if not paths:
            print(style.muted("no notes changed outside the scripts"))
        for path in paths:
            diff = vault.diff(path)
            print(f"=== {vault.rel(path)}")
            print(diff if diff else "no previous copy on this machine: read the note" if diff is None else "no change")
    elif command == "context":
        found = vault.problems()
        edited = [line for line in found if "changed outside the scripts" in line]
        if found:
            parts = ([f"{len(edited)} notes edited outside Copilot"] if edited else []) + (
                [f"{len(found) - len(edited)} other things to review (missing metadata, stale indexes...)"]
                if len(found) > len(edited) else [])
            print(f"Docs vault {to_stored_path(vault.root)}: {' and '.join(parts)}. Tell the user, and when they "
                  "agree follow the docs:index skill: `docs.py changes` shows what changed in the edited notes.")
        line = vault.project_line(resolve(args.cwd))
        if line:
            print(line)


def parse_args() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--path", help="docs instance (default: the registered one)")
    parser = argparse.ArgumentParser(description="Notes, groups and indexes of the docs system (used by Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", parents=[common])
    new = commands.add_parser("new", parents=[common], help="create a note")
    new.add_argument("--title", required=True)
    new.add_argument("--group", required=True)
    new.add_argument("--description", required=True)
    new.add_argument("--type")
    new.add_argument("--field", action="append", default=[], metavar="FIELD=VALUE", help="catalog field (repeatable)")
    new.add_argument("--source", action="append", default=[])
    new.add_argument("--alias", action="append", default=[])
    new.add_argument("--body-file", help="file with the body of the note (without the title)")
    new.add_argument("--create-missing", action="store_true", help="add catalog terms that don't exist")
    new.add_argument("--json", action="store_true")

    group = commands.add_parser("group-new", parents=[common], help="create a group")
    group.add_argument("--name", required=True)
    group.add_argument("--parent", required=True)
    group.add_argument("--description", required=True)

    setter = commands.add_parser("set", parents=[common], help="change metadata")
    setter.add_argument("ref")
    setter.add_argument("assignments", nargs="+", metavar="FIELD=VALUE")
    setter.add_argument("--create-missing", action="store_true")
    touch = commands.add_parser("touch", parents=[common], help="record a change in the dates")
    touch.add_argument("refs", nargs="+")
    touch.add_argument("--metadata", action="store_true", help="without git: only the metadata changed")
    move = commands.add_parser("move", parents=[common], help="move or rename a note")
    move.add_argument("ref")
    move.add_argument("--to", required=True)
    move.add_argument("--name")
    group_move = commands.add_parser("group-move", parents=[common], help="move or rename a group")
    group_move.add_argument("group")
    group_move.add_argument("--to")
    group_move.add_argument("--name")
    group_move.add_argument("--dry-run", action="store_true")
    group_merge = commands.add_parser("group-merge", parents=[common], help="merge a group into another")
    group_merge.add_argument("group")
    group_merge.add_argument("--into", required=True)
    group_merge.add_argument("--dry-run", action="store_true")
    group_remove = commands.add_parser("group-remove", parents=[common], help="remove an empty group")
    group_remove.add_argument("group")
    group_remove.add_argument("--dry-run", action="store_true")
    index = commands.add_parser("index", parents=[common], help="regenerate indexes")
    index.add_argument("group", nargs="?")
    index.add_argument("--all", action="store_true")
    index.add_argument("--dry-run", action="store_true")
    find = commands.add_parser("find", parents=[common], help="search the metadata")
    find.add_argument("text")
    find.add_argument("--field")
    find.add_argument("--group")
    find.add_argument("--json", action="store_true")
    check = commands.add_parser("check", parents=[common], help="what is wrong or changed")
    check.add_argument("--summary", action="store_true")
    check.add_argument("--accept", action="store_true", help="take the current files as the baseline")
    changes = commands.add_parser("changes", parents=[common], help="what changed in notes edited outside the scripts")
    changes.add_argument("refs", nargs="*")
    context = commands.add_parser("context", parents=[common])
    context.add_argument("--cwd", default=os.getcwd())
    hook = commands.add_parser("hook")
    hook.add_argument("event", choices=("post-edit", "stop"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run(args)
    except (DocsError, NoteError, CatalogError, SystemsError, FrontmatterError) as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
