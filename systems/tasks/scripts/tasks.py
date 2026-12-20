#!/usr/bin/env python3
"""
Task notes of the tasks system: create them, find and list them, change their status, fields and relations,
and generate the files that depend on the options (status diagram, template note, Bases view, property types).

Copilot runs it from the tasks skills. Standard library only.

Usage (every command accepts --path INSTANCE; without it, the registered tasks instance is used):
  tasks.py new --title T --description D --priority P --type X --contact C [--contact C2] [--project P]... [--difficulty D]
               [--status S --reason R] [--id ID] [--url URL] [--due YYYY-MM-DD] [--parent REF]
               [--depends-on REF]... [--related REF]... [--create-missing] [--json]
  tasks.py show REF [--json]              fields and relations of a task (REF: id, title or path)
  tasks.py find TEXT [--json]             tasks whose id, title or description contains TEXT
  tasks.py list [--open] [--status S]... [--project P] [--contact C] [--parent REF] [--json]
  tasks.py set-status REF --to S --reason R
  tasks.py set-status REF --record --reason R
                                          the status was changed by hand: log that change (the date is the one of
                                          the edit) with its reason, after checking the workflow allows it
  tasks.py set-personal-status REF --to S   (empty S clears it; new values are added to the list)
  tasks.py set REF FIELD=VALUE...         description, priority, difficulty, task_type, due_date, url, parent,
                                          projects, contacts, depends_on, related (lists: comma separated)
  tasks.py relations REF [--json]         parent, subtasks, dependencies, dependents and related tasks
  tasks.py order REF [--json]             development order of the subtasks (or of the dependency chain)
  tasks.py contacts | projects [--json]   name, description, aliases and own fields (terms of the shared
                                          catalogs, once the instance uses them; an alias resolves to its term)
  tasks.py new-contact NAME [--company C] [--role R] [--description D] [--alias A]...
  tasks.py new-project NAME [--from DIR] [--repository OWNER/REPO] [--description D] [--alias A]...
                                          --from: the project's code folder; its repo is saved, and its folder
                                          name as an alias, so every machine recognises it (no paths are saved)
  tasks.py states [--mermaid]             the status workflow in use
  tasks.py render                         regenerate the status note; create the template and the base if missing
  tasks.py check [--accept]               tasks edited outside the scripts (in Obsidian, or created from the
                                          template): accepts the valid changes (dates, aliases) and reports the
                                          ones to fix with the user; prints nothing when all is right. --accept
                                          takes every task as it is
  tasks.py touch REF                      record an edit of a task: its dates (the edit's) and its reviewed version
  tasks.py context --cwd DIR              short summary for the session context
  tasks.py hook post-edit | hook stop     plugin hooks: remember the tasks Copilot edits and touch them at the end
                                          of the turn

Before changing a task edited outside the scripts, every command reviews that edit as `check` does. Dates and times
are written in the vault's time zone (the timezone option).
"""

import os
import sys

# The shared modules (_frontmatter, _notes, _systems...) live in ~/.copilot/scripts-tools/tools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import _style as style
from _dates import now_stamp, today as vault_today
from _frontmatter import Frontmatter, FrontmatterError, join_note, split_note
from _notes import (ChangeTracker, Note, NoteError, body_link, changed_parts, find_notes, linked_names,
                    merge_property_types, remember_edit, safe_filename, take_edits, within)
from _paths import resolve, to_stored_path
from _shared_catalogs import CatalogError, Catalogs, catalog_announcer, fold, missing_project_line
from _systems import Instance, SystemsError, load_instance

SYSTEM_ID = "tasks"
FILE_CLASS = "fileClass"
ALIASES = "aliases"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?)?$")
# Canonical fields of a task note, in the order they are written
TASK_FIELDS = ("id", "description", "priority", "status", "status_reason", "personal_status", "difficulty",
               "task_type", "due_date", "end_date", "created", "modified", "metadata_modified", "projects", "contacts",
               "url", "parent", "depends_on", "related")
# Dates the scripts keep: a change in them alone isn't an edit
STAMP_FIELDS = ("created", "modified", "metadata_modified")
LIST_FIELDS = {"projects", "contacts", "depends_on", "related"}
TASK_LINK_FIELDS = {"parent", "depends_on", "related"}
SETTABLE_FIELDS = {"description", "priority", "difficulty", "task_type", "due_date", "url", "parent", "projects",
                   "contacts", "depends_on", "related"}
# Fields validated against an option list of the instance
CHOICE_OPTIONS = {"priority": "priorities", "difficulty": "difficulties", "task_type": "task_types"}
PROPERTY_TYPES = {"due_date": "date", "end_date": "datetime", "created": "datetime", "modified": "datetime",
                  "metadata_modified": "datetime", "projects": "multitext", "contacts": "multitext",
                  "depends_on": "multitext", "related": "multitext"}
DUE_SOON_DAYS = 7


class TaskError(Exception):
    """A task operation can't be done with the data given (unknown task, invalid value, forbidden status change...)."""


# --- Workflow ---------------------------------------------------------------------------------

@dataclass
class Workflow:
    """The statuses a task can have and which changes between them are allowed."""
    mode: str
    states: list
    initial: str
    final: list
    transitions: dict

    @classmethod
    def from_dict(cls, data: dict) -> "Workflow":
        return cls(data.get("mode", "flow"), data["states"], data.get("initial", data["states"][0]),
                   data.get("final", []), data.get("transitions", {}))

    def allowed(self, current: str) -> list[str]:
        if self.mode == "free":
            return [state for state in self.states if state != current]
        return self.transitions.get(current, [])

    def check(self, current: str, target: str) -> None:
        """Raises if `target` isn't a status or can't be reached from `current`."""
        if target not in self.states:
            raise TaskError(f"'{target}' is not a status. Statuses: {', '.join(self.states)}")
        if target == current:
            raise TaskError(f"the task is already in '{target}'")
        if current in self.states and target not in self.allowed(current):
            raise TaskError(f"can't change from '{current}' to '{target}'. "
                            f"Allowed: {', '.join(self.allowed(current)) or 'none'}")

    def mermaid(self) -> str:
        """The workflow as a Mermaid state diagram. Statuses get safe ids, so any name works as a label."""
        ids = {state: f"s{index}" for index, state in enumerate(self.states)}
        lines = ["stateDiagram-v2"] + [f'    state "{state}" as {ids[state]}' for state in self.states]
        lines.append(f"    [*] --> {ids[self.initial]}")
        if self.mode == "flow":
            lines += [f"    {ids[source]} --> {ids[target]}" for source, targets in self.transitions.items() for target in targets]
        lines += [f"    {ids[state]} --> [*]" for state in self.final]
        return "\n".join(lines)


# --- The tasks instance --------------------------------------------------------------------------

class TaskBook:
    """The tasks instance: its folders, its labels in the instance language and the operations on its notes."""

    def __init__(self, instance: Instance):
        self.instance = instance
        self.root = instance.path
        self.workflow = Workflow.from_dict(instance.options["workflow"])
        self.tracker = ChangeTracker(self.root)
        # Instances before 1.4.0 have no modified dates: their edits aren't reviewed until they are migrated
        self.reviews = "modified" in instance.config.get("labels", {}).get("fields", {})

    # Dates, in the vault's time zone

    def stamp(self) -> str:
        """Now, as the dates of a task are written: `2026-12-20T22:53:37`."""
        return now_stamp(self.root)

    def history_time(self, stamp: str | None = None) -> str:
        """A moment as the history lines write it: `2026-12-20 22:53`."""
        return (stamp or self.stamp())[:16].replace("T", " ")

    # Labels and folders

    def field(self, key: str) -> str:
        return self.instance.label("fields", key)

    def text(self, group: str, key: str) -> str:
        return self.instance.label(group, key)

    def folder(self, key: str) -> Path:
        return self.root / self.text("folders", key)

    # Reading notes

    def catalog_of(self, folder_key: str) -> tuple[Catalogs, str] | None:
        """
        The shared catalog that holds the contacts or the projects, and its name, when the instance uses catalogs
        (its folder is inside the catalogs folder of the vault). None for an instance not migrated yet.
        """
        labels = self.instance.config.get("labels", {}).get("catalog")
        if not labels or folder_key not in ("contacts", "projects"):
            return None
        catalogs = Catalogs(self.root, labels,
                            descriptions=self.instance.config.get("labels", {}).get("catalog_descriptions"))
        folder = self.folder(folder_key)
        return (catalogs, folder.name) if folder.parent.resolve() == catalogs.root.resolve() else None

    def ensure_catalog(self, folder_key: str) -> tuple[Catalogs, str] | None:
        """The catalog of contacts or projects, created with its index if it doesn't exist yet."""
        found = self.catalog_of(folder_key)
        if found:
            catalogs, name = found
            descriptions = self.instance.config.get("labels", {}).get("catalog_descriptions", {})
            catalogs.ensure_type(name, descriptions.get(name, ""))
        return found

    def notes_of(self, folder_key: str, class_key: str) -> list[Note]:
        """
        Notes of a folder whose fileClass is the one of `class_key` (task, contact, project). Contacts and projects
        in a shared catalog are every term of it, whatever their fileClass (other systems add terms too).
        """
        found = self.catalog_of(folder_key)
        if found:
            catalogs, name = found
            return [Note.read(path) for path in catalogs.terms(name)] if catalogs.type_folder(name).is_dir() else []
        value = self.text("values", class_key)
        notes = [Note.read(path) for path in find_notes(self.folder(folder_key))]
        return [note for note in notes if note.frontmatter.get(FILE_CLASS) == value]

    def tasks(self) -> list[Note]:
        return self.notes_of("tasks", "task")

    def get(self, note: Note, key: str):
        return note.frontmatter.get(self.field(key))

    def links(self, note: Note, key: str) -> list[str]:
        """Note names a link field points to."""
        return [name for value in note.frontmatter.get_list(self.field(key)) for name in linked_names(str(value))]

    def find(self, ref: str, tasks: list[Note] | None = None) -> Note:
        """A task by path, id or title (exact first, then a unique partial match)."""
        path = resolve(ref)
        if path.is_file():
            return Note.read(path)
        tasks = tasks if tasks is not None else self.tasks()
        wanted = ref.strip().lower().removeprefix("[[").removesuffix("]]")
        exact = [task for task in tasks if wanted in (str(self.get(task, "id") or "").lower(), task.name.lower())]
        if len(exact) == 1:
            return exact[0]
        partial = [task for task in tasks if wanted in task.name.lower()]
        if len(partial) == 1:
            return partial[0]
        if not partial:
            raise TaskError(f"no task matches '{ref}'")
        raise TaskError(f"'{ref}' matches several tasks: {', '.join(task.name for task in partial)}")

    def named(self, folder_key: str, class_key: str, name: str) -> Note | None:
        """
        A contact or project note by name, or None if there is none. In a shared catalog, the name is compared
        without case or accents and an alias of a term gives that term; before the migration, case-insensitive.
        """
        found = self.catalog_of(folder_key)
        if found:
            catalogs, catalog = found
            if not catalogs.type_folder(catalog).is_dir():
                return None
            path = catalogs.resolve(catalog, name)
            return Note.read(path) if path else None
        wanted = name.strip().lower().removeprefix("[[").removesuffix("]]")
        return next((note for note in self.notes_of(folder_key, class_key) if note.name.lower() == wanted), None)

    def links_to(self, note: Note, key: str, folder_key: str, class_key: str, name: str) -> bool:
        """Whether a contacts or projects field of a task points to `name` (or to the term it is an alias of)."""
        term = self.named(folder_key, class_key, name)
        wanted = fold(term.name if term else name)
        return any(fold(linked) == wanted for linked in self.links(note, key))

    # Values

    def check_choice(self, key: str, value: str) -> None:
        allowed = self.instance.options.get(CHOICE_OPTIONS[key], [])
        if allowed and value not in allowed:
            raise TaskError(f"'{value}' is not a valid {self.field(key)}. Options: {', '.join(allowed)}")

    def next_id(self, tasks: list[Note]) -> str:
        """Next local id: the prefix and the next free number, with four digits."""
        prefix = self.instance.options.get("id_prefix", "T")
        pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
        numbers = [int(match.group(1)) for task in tasks if (match := pattern.match(str(self.get(task, "id") or "")))]
        return f"{prefix}-{max(numbers, default=0) + 1:04d}"

    def priority_rank(self, note: Note) -> int:
        """Position of the task's priority in the list (higher means more urgent); -1 if it has none."""
        priorities = self.instance.options.get("priorities", [])
        value = self.get(note, "priority")
        return priorities.index(value) if value in priorities else -1

    def is_open(self, note: Note) -> bool:
        return self.get(note, "status") not in self.workflow.final

    # Contacts and projects

    def contact_or_project(self, kind: str, name: str, create_missing: bool) -> Note:
        """The contact or project note with that name. If it doesn't exist, it is created only with `create_missing`."""
        folder_key = "contacts" if kind == "contact" else "projects"
        note = self.named(folder_key, kind, name)
        if note:
            return note
        if not create_missing:
            existing = ", ".join(note.name for note in self.notes_of(folder_key, kind)) or "none yet"
            raise TaskError(f"{kind} '{name}' doesn't exist (existing: {existing}). Create it with --create-missing")
        return self.create_contact(name) if kind == "contact" else self.create_project(name)

    def create_term(self, folder_key: str, class_key: str, name: str, values: dict, description: str = "",
                    aliases: list[str] = ()) -> Note:
        """A new contact or project: a term of its shared catalog (its `catalog` field says what it is; the index is
        updated) or, before the migration to catalogs, a note in its own folder marked with its fileClass."""
        path = self.folder(folder_key) / f"{safe_filename(name)}.md"
        if path.exists():
            raise TaskError(f"the {class_key} {path.stem} already exists")
        found = self.ensure_catalog(folder_key)
        if found:
            catalogs, catalog = found
            try:
                return Note.read(catalogs.add_term(catalog, name, description, extra=values, aliases=list(aliases)))
            except CatalogError as error:
                raise TaskError(str(error)) from error
        values = {**values, FILE_CLASS: self.text("values", class_key)}
        note = Note(path, Frontmatter.from_dict(values), "")
        note.save()
        return note

    def create_contact(self, name: str, company: str = "", role: str = "", description: str = "",
                       aliases: list[str] = ()) -> Note:
        return self.create_term("contacts", "contact", name,
                                {self.field("company"): company or None, self.field("role"): role or None}, description,
                                aliases)

    def create_project(self, name: str, folder: Path | None = None, repository: str = "", description: str = "",
                       aliases: list[str] = ()) -> Note:
        """A new project. With `folder` (its code), the repo and the folder name are taken from it."""
        values = {self.field("repository"): repository or None}
        found = self.catalog_of("projects")
        if folder is not None and found:
            values, aliases = found[0].project_values(name, folder, repository, aliases)
        return self.create_term("projects", "project", name, values, description, aliases)

    # Creating a task

    def history_line(self, previous: str, current: str, reason: str, stamp: str | None = None) -> str:
        """A line of the history: `- 2026-11-23 10:15 · pendiente → en_curso · reason` (no previous status when created)."""
        change = f"{previous} → {current}" if previous else f"→ {current}"
        return f"- {self.history_time(stamp)} · {change} · {reason}"

    def task_body(self, remote_link: str, history: str) -> str:
        """Sections of a new task note, with one subsection per area in the analysis and the technical summary."""
        heading = lambda key: self.text("headings", key)  # noqa: E731 - short local alias
        areas = self.instance.options.get("areas", [])
        lines = [f"> [!info] {remote_link}", ""] if remote_link else []
        lines += [f"# {heading('summary')}", "", f"# {heading('checklist')}", "", f"# {heading('analysis')}", ""]
        for area in areas:
            lines += [f"## {area}", ""]
        lines += [f"# {heading('technical_summary')}", ""]
        for area in areas:
            lines += [f"## {area}", "", f"### {heading('done')}", "", f"### {heading('pending')}", ""]
        lines += [f"# {heading('apply')}", "", f"# {heading('history')}", "", history, ""]
        return "\n".join(lines)

    def create_task(self, title: str, description: str, priority: str, task_type: str, contacts: list[str],
                    projects: list[str],
                    difficulty: str | None = None, status: str | None = None, reason: str | None = None,
                    task_id: str | None = None, url: str | None = None, due: str | None = None,
                    parent: str | None = None, depends_on: list[str] = (), related: list[str] = (),
                    create_missing: bool = False) -> Note:
        """
        Creates the folder of a task with its note (and its remote note if it has a URL). Validates every value
        before writing anything, so a wrong value leaves nothing half created.
        """
        tasks = self.tasks()

        # Validate everything first
        if not description.strip():
            raise TaskError(f"a task needs a {self.field('description')}: one line saying what it is about")
        if not contacts:
            raise TaskError(f"a task needs at least one {self.field('contacts')}")
        self.check_choice("priority", priority)
        self.check_choice("task_type", task_type)
        difficulties = self.instance.options.get("difficulties", [])
        difficulty = difficulty or (difficulties[0] if difficulties else None)
        if difficulty:
            self.check_choice("difficulty", difficulty)
        status = status or self.workflow.initial
        if status not in self.workflow.states:
            raise TaskError(f"'{status}' is not a status. Statuses: {', '.join(self.workflow.states)}")
        if due and not DATE.match(due):
            raise TaskError(f"the due date must be YYYY-MM-DD, not '{due}'")
        task_id = task_id or self.next_id(tasks)
        if any(str(self.get(task, "id")) == task_id for task in tasks):
            raise TaskError(f"there is already a task with id {task_id}")
        name = safe_filename(f"{task_id} {title}")
        path = self.folder("tasks") / name / f"{name}.md"
        if path.exists():
            raise TaskError(f"{path.relative_to(self.root)} already exists")
        parent_note = self.find(parent, tasks) if parent else None
        dependency_notes = [self.find(ref, tasks) for ref in depends_on]
        related_notes = [self.find(ref, tasks) for ref in related]
        contact_notes = [self.contact_or_project("contact", contact, create_missing) for contact in contacts]
        project_notes = [self.contact_or_project("project", project, create_missing) for project in projects]

        # Write the note
        reason = reason or self.text("texts", "created_reason")
        remote_name = f"{task_id} {self.text('names', 'remote_note')}"
        remote_link = body_link(remote_name, self.text('texts', 'remote_link')) if url else ""
        stamp = self.stamp()
        values = {
            "id": task_id, "description": description.strip(), "priority": priority, "status": status,
            "status_reason": reason, "personal_status": None, "difficulty": difficulty, "task_type": task_type,
            "due_date": due, "end_date": stamp if status in self.workflow.final else None, "created": stamp,
            "modified": stamp, "metadata_modified": stamp,
            "projects": [f"[[{note.name}]]" for note in project_notes],
            "contacts": [f"[[{note.name}]]" for note in contact_notes],
            "url": url, "parent": f"[[{parent_note.name}]]" if parent_note else None,
            "depends_on": [f"[[{note.name}]]" for note in dependency_notes],
            "related": [f"[[{note.name}]]" for note in related_notes],
        }
        frontmatter = Frontmatter()
        if name != f"{task_id} {title}":
            frontmatter.set(ALIASES, [title])
        for key in TASK_FIELDS:
            frontmatter.set(self.field(key), values[key])
        frontmatter.set(FILE_CLASS, self.text("values", "task"))
        note = Note(path, frontmatter, self.task_body(remote_link, self.history_line("", status, reason, stamp)))
        note.save()
        self.tracker.record([note.path])
        (path.parent / self.text("folders", "resources")).mkdir(exist_ok=True)
        if url:
            remote_body = f"# {self.text('headings', 'remote')}\n\n{url}\n\n## {self.text('headings', 'comments')}\n"
            Note(path.parent / f"{remote_name}.md", Frontmatter(), remote_body).save()
        return note

    # Changing a task

    def set_status(self, note: Note, target: str, reason: str) -> None:
        """Changes the status if the workflow allows it, with a new reason, and logs the change in the history."""
        if not reason.strip():
            raise TaskError(f"a status change needs a reason ({self.field('status_reason')})")
        self.prepare(note)
        current = str(self.get(note, "status") or "")
        self.workflow.check(current, target)
        self.apply_status(note, current, target, reason.strip(), self.stamp())
        self.save(note, body_changed=True)

    def apply_status(self, note: Note, previous: str, target: str, reason: str, stamp: str) -> None:
        """The status, its reason, the end date and the history line of a status change made at `stamp`."""
        note.frontmatter.set(self.field("status"), target)
        note.frontmatter.set(self.field("status_reason"), reason)
        if target in self.workflow.final:
            note.frontmatter.set(self.field("end_date"), stamp)
        elif previous in self.workflow.final:
            note.frontmatter.set(self.field("end_date"), None)
        self.append_history(note, self.history_line(previous, target, reason, stamp))

    def record_status(self, note: Note, reason: str) -> str:
        """
        Logs a status change made by hand (in Obsidian): the history line, the reason and the end date, dated at the
        edit, after checking the workflow allows it. The status itself was already changed. Returns the change.
        """
        if not reason.strip():
            raise TaskError(f"a status change needs a reason ({self.field('status_reason')})")
        before = self.reviewed_frontmatter(note)
        if before is None:
            raise TaskError(f"{note.name} has no reviewed version on record to compare its status with")
        previous, current = str(before.get(self.field("status")) or ""), str(self.get(note, "status") or "")
        if previous == current:
            raise TaskError(f"the status of {note.name} is still '{current}', as in its reviewed version")
        self.workflow.check(previous, current)
        stamp = self.tracker.edit_date(note.path)
        self.apply_status(note, previous, current, reason.strip(), stamp)
        problems = self.validate(note)
        if problems:
            raise TaskError(f"{note.name}: " + "; ".join(problems))
        note.frontmatter.set(self.field("modified"), stamp)
        note.frontmatter.set(self.field("metadata_modified"), stamp)
        self.write(note)
        return f"{previous} → {current}"

    def append_history(self, note: Note, line: str) -> None:
        heading = self.text("headings", "history")
        if not note.has_section(heading, level=1):
            note.append_section(heading, level=1)
        note.append_to_section(heading, [line], level=1)

    def set_personal_status(self, note: Note, value: str) -> None:
        """Personal status, separate from the workflow. A new value is added to the instance's list."""
        value = value.strip()
        note.frontmatter.set(self.field("personal_status"), value or None)
        known = self.instance.options.setdefault("personal_statuses", [])
        self.prepare(note)
        if value and value not in known:
            known.append(value)
            self.instance.save_config()
        self.save(note)

    def set_fields(self, note: Note, assignments: dict[str, str], create_missing: bool) -> list[str]:
        """Sets fields by their canonical name. Validates every value before changing the note. Returns what changed."""
        unknown = set(assignments) - SETTABLE_FIELDS
        if unknown:
            raise TaskError(f"can't set {', '.join(sorted(unknown))}. Fields: {', '.join(sorted(SETTABLE_FIELDS))}. "
                            "The status changes with set-status")
        tasks = self.tasks()
        self.prepare(note, tasks)
        new_values = {}
        for key, raw in assignments.items():
            raw = raw.strip()
            if key == "description" and not raw:
                raise TaskError(f"the {self.field('description')} can't be empty")
            items = [item.strip() for item in raw.split(",") if item.strip()]
            if key in CHOICE_OPTIONS and raw:
                self.check_choice(key, raw)
            if key == "due_date" and raw and not DATE.match(raw):
                raise TaskError(f"the due date must be YYYY-MM-DD, not '{raw}'")
            if key in ("contacts", "projects"):
                kind = "contact" if key == "contacts" else "project"
                if key == "contacts" and not items:
                    raise TaskError(f"a task needs at least one {self.field('contacts')}")
                new_values[key] = [f"[[{self.contact_or_project(kind, item, create_missing).name}]]" for item in items]
            elif key in TASK_LINK_FIELDS:
                linked = [f"[[{self.find(item, tasks).name}]]" for item in items]
                if note.name in {link[2:-2] for link in linked}:
                    raise TaskError("a task can't point to itself")
                new_values[key] = (linked[0] if linked else None) if key == "parent" else linked
            else:
                new_values[key] = raw or None
        for key, value in new_values.items():
            note.frontmatter.set(self.field(key), value)
        self.save(note)
        return [f"{self.field(key)} = {value}" for key, value in new_values.items()]

    # Writing and reviewing

    def write(self, note: Note) -> None:
        """Saves a task and records it as reviewed."""
        note.save()
        if self.reviews:
            self.tracker.record([note.path])

    def save(self, note: Note, body_changed: bool = False) -> None:
        """Saves a change made by the scripts: its metadata date (and the body's, when the body changed)."""
        if not self.reviews:
            note.save()
            return
        stamp = self.stamp()
        note.frontmatter.set(self.field("metadata_modified"), stamp)
        if body_changed:
            note.frontmatter.set(self.field("modified"), stamp)
        self.write(note)

    def reviewed_frontmatter(self, note: Note) -> Frontmatter | None:
        """The properties of the last reviewed version of a task, or None if there is none."""
        text = self.tracker.baseline(note.path)
        if text is None:
            return None
        try:
            return split_note(text)[0]
        except (FrontmatterError, ValueError):
            return None

    def history_lines(self, text: str) -> list[str]:
        """The lines of the history section of a task's text."""
        try:
            note = Note(Path("task.md"), *split_note(text))
            return [line.strip() for line in note.section(self.text("headings", "history"), level=1).splitlines()
                    if line.strip().startswith("- ")]
        except (NoteError, FrontmatterError, ValueError):
            return []

    def validate(self, note: Note, tasks: list[Note] | None = None) -> list[str]:
        """
        What is wrong in the properties of a task: values outside the options, the workflow or the catalogs, dates in
        the wrong format, missing links. A contact or project written as an alias (or with other case or accents) is
        set to its term's name, which isn't a problem.
        """
        problems = []
        if not str(self.get(note, "id") or "").strip():
            problems.append(f"no {self.field('id')}")
        for key, option in CHOICE_OPTIONS.items():
            value, allowed = self.get(note, key), self.instance.options.get(option, [])
            if value and allowed and value not in allowed:
                problems.append(f"{self.field(key)} '{value}' is not one of {', '.join(allowed)}")
        status = self.get(note, "status")
        if status not in self.workflow.states:
            problems.append(f"{self.field('status')} '{status}' is not one of {', '.join(self.workflow.states)}")
        due = self.get(note, "due_date")
        if due and not DATE.match(str(due)):
            problems.append(f"{self.field('due_date')} '{due}' is not YYYY-MM-DD")
        for key in ("end_date", *STAMP_FIELDS):
            value = self.get(note, key)
            if value and not DATE_TIME.match(str(value)):
                problems.append(f"{self.field(key)} '{value}' is not YYYY-MM-DDTHH:MM")
        for key, kind in (("contacts", "contact"), ("projects", "project")):
            names, fixed = self.links(note, key), []
            if key == "contacts" and not names:
                problems.append(f"no {self.field('contacts')}")
            for name in names:
                term = self.named(key, kind, name)
                if term is None:
                    problems.append(f"{self.field(key)} '{name}' is not in the catalog")
                fixed.append(f"[[{term.name if term else name}]]")
            if names and fixed != [f"[[{name}]]" for name in names]:
                note.frontmatter.set(self.field(key), fixed)
        known = {task.name for task in (tasks if tasks is not None else self.tasks())}
        for key in TASK_LINK_FIELDS:
            missing = [name for name in self.links(note, key) if name not in known]
            if missing:
                problems.append(f"{self.field(key)}: no task named {', '.join(missing)}")
        return problems

    def status_problems(self, note: Note, before: Frontmatter, before_text: str) -> list[str]:
        """A status changed by hand needs a status the workflow allows and its history line with the reason."""
        previous, current = str(before.get(self.field("status")) or ""), str(self.get(note, "status") or "")
        if previous == current or current not in self.workflow.states:
            return []
        if previous in self.workflow.states and current not in self.workflow.allowed(previous):
            return [f"{self.field('status')} changed by hand from '{previous}' to '{current}', which the workflow "
                    f"doesn't allow: set it back, or ask the user which status it really is"]
        added = set(self.history_lines(join_note(note.frontmatter, note.body))) - set(self.history_lines(before_text))
        if not any(f"{previous} → {current}" in line for line in added):
            return [f"{self.field('status')} changed by hand from '{previous}' to '{current}' without its history "
                    f'line: ask the user why, then TASKS set-status "{note.name}" --record --reason "<why>"']
        return []

    def review(self, note: Note, tasks: list[Note] | None = None) -> list[str]:
        """
        Reviews a task edited outside the scripts, or created by hand. If its change is valid, it is accepted: its
        dates become the edit's (body and metadata apart), aliases become term names and it is recorded as reviewed.
        Otherwise returns what has to be fixed with the user, and the task stays pending.
        """
        before_text = self.tracker.baseline(note.path)
        before = self.reviewed_frontmatter(note)
        problems = self.validate(note, tasks)
        if before is not None:
            problems += self.status_problems(note, before, before_text or "")
        if problems:
            return problems
        self.touch(note)
        return []

    def touch(self, note: Note) -> list[str]:
        """
        Dates an edit: `modified` if the body changed, `metadata_modified` if the properties did (not counting the
        dates), both at the moment of the edit. Records the task as reviewed. Returns the fields it set.
        """
        ignored = {self.field(key) for key in STAMP_FIELDS}
        text = join_note(note.frontmatter, note.body)
        body_changed, meta_changed = changed_parts(self.tracker.baseline(note.path), text, ignored)
        stamp, done = self.tracker.edit_date(note.path), []
        if body_changed:
            note.frontmatter.set(self.field("modified"), stamp)
            done.append(self.field("modified"))
        if meta_changed:
            note.frontmatter.set(self.field("metadata_modified"), stamp)
            done.append(self.field("metadata_modified"))
        self.write(note)
        return done

    def prepare(self, note: Note, tasks: list[Note] | None = None) -> None:
        """Before a script changes a task: an edit made outside the scripts is reviewed first, or the change stops."""
        if self.reviews and self.tracker.unreviewed([note.path]):
            problems = self.review(note, tasks)
            if problems:
                raise TaskError(f"{note.name} was edited outside the scripts and needs review first: "
                                + "; ".join(problems))

    def check(self, accept: bool = False) -> list[str]:
        """
        Reviews every task edited outside the scripts or created by hand (see `review`). Returns one line per task
        that needs the user, plus the tasks without a description. With `accept`, takes every task as it is.
        """
        if not self.reviews:
            return []
        tasks = self.tasks()
        paths = [task.path for task in tasks]
        if accept:
            self.tracker.changed(paths, accept=True)
            return []
        changed, unknown = self.tracker.classify(paths)
        found = []
        for path in changed + unknown:
            note = Note.read(path)
            problems = self.review(note, tasks)
            if problems:
                found.append(f"{note.name}: " + "; ".join(problems))
        missing = [task.name for task in tasks if not str(self.get(task, "description") or "").strip()]
        if missing:
            found.append(f"without {self.field('description')} (propose one when the task is opened): "
                         + ", ".join(missing))
        return found

    # Relations

    def relations(self, note: Note) -> dict:
        """Parent, subtasks, dependencies, dependents and related tasks (in both directions) of a task."""
        tasks = self.tasks()
        name = note.name
        related = set(self.links(note, "related")) | {task.name for task in tasks if name in self.links(task, "related")}
        parent = self.links(note, "parent")
        return {
            "task": name,
            "parent": parent[0] if parent else None,
            "subtasks": [task.name for task in tasks if name in self.links(task, "parent")],
            "depends_on": self.links(note, "depends_on"),
            "dependents": [task.name for task in tasks if name in self.links(task, "depends_on")],
            "related": sorted(related - {name}),
        }

    def order(self, note: Note) -> list[dict]:
        """
        Development order of the subtasks of a task, or, if it has none, of the task and the tasks it depends on
        (directly or not). A task goes after the ones it depends on; between free ones, higher priority first.
        Raises if the dependencies form a cycle.
        """
        tasks = self.tasks()
        by_name = {task.name: task for task in tasks}
        group = [task for task in tasks if note.name in self.links(task, "parent")]
        if not group:
            names, pending = set(), [note.name]
            while pending:
                current = pending.pop()
                if current in names or current not in by_name:
                    continue
                names.add(current)
                pending += self.links(by_name[current], "depends_on")
            group = [by_name[name] for name in names]
        names = {task.name for task in group}
        waiting = {task.name: {dep for dep in self.links(task, "depends_on") if dep in names} for task in group}
        ordered = []
        while waiting:
            ready = [by_name[name] for name, deps in waiting.items() if not deps]
            if not ready:
                raise TaskError(f"the dependencies form a cycle between: {', '.join(sorted(waiting))}")
            ready.sort(key=lambda task: (-self.priority_rank(task), str(self.get(task, "id"))))
            for task in ready:
                blocked_by = [dep for dep in self.links(task, "depends_on") if dep in by_name and self.is_open(by_name[dep])]
                ordered.append({"task": task.name, "status": self.get(task, "status"), "open_dependencies": blocked_by})
                waiting.pop(task.name)
            done = {task.name for task in ready}
            waiting = {name: deps - done for name, deps in waiting.items()}
        return ordered

    # Generated files

    def states_note(self) -> str:
        """Content of the status workflow note: the diagram, the initial and final statuses and the allowed changes."""
        workflow = self.workflow

        def text(key: str) -> str:
            return self.text("texts", key)

        lines = [text("states_intro"), "", "```mermaid", workflow.mermaid(), "```", "",
                 f"## {self.text('headings', 'states')}", "",
                 f"- **{text('initial')}**: {workflow.initial}",
                 f"- **{text('final')}**: {', '.join(workflow.final) or '-'}", ""]
        lines += [f"## {self.text('headings', 'transitions')}", ""]
        if workflow.mode == "free":
            lines.append(text("free_mode"))
        else:
            lines += [f"| {self.field('status')} | → |", "|---|---|"]
            lines += [f"| {state} | {', '.join(workflow.allowed(state)) or '-'} |" for state in workflow.states]
        return "\n".join(lines) + "\n"

    def template_note(self) -> Note:
        """Template for Obsidian's core Templates plugin, to create a task by hand with the same structure."""
        frontmatter = Frontmatter()
        for key in TASK_FIELDS:
            frontmatter.set(self.field(key), [] if key in LIST_FIELDS else None)
        frontmatter.set(self.field("status"), self.workflow.initial)
        frontmatter.set(self.field("status_reason"), self.text("texts", "created_reason"))
        for key in STAMP_FIELDS:
            frontmatter.set(self.field(key), "{{date:YYYY-MM-DDTHH:mm}}")
        frontmatter.set(FILE_CLASS, self.text("values", "task"))
        history = f"- {{{{date:YYYY-MM-DD}}}} {{{{time:HH:mm}}}} · → {self.workflow.initial} · {self.text('texts', 'created_reason')}"
        path = self.folder("templates") / f"{self.text('names', 'task_template')}.md"
        return Note(path, frontmatter, self.task_body("", history))

    def base_file(self) -> str:
        """Obsidian Bases views of the tasks: the open ones grouped by status, and all of them."""
        status = self.field("status")
        task_class = self.text("values", "task")
        tasks_folder = self.text("folders", "tasks")
        columns = ["file.name"] + [self.field(key) for key in ("description", "priority", "status", "status_reason",
                                                                "due_date", "projects", "contacts", "personal_status")]
        order = [f"      - {column}" for column in columns]
        # Each filter is a Bases expression; in YAML it goes between single quotes because it contains double quotes
        not_final = [f"        - '{status} != \"{state}\"'" for state in self.workflow.final]
        return "\n".join([
            "filters:",
            "  and:",
            f"    - '{FILE_CLASS} == \"{task_class}\"'",
            f"    - 'file.inFolder(\"{tasks_folder}\")'",
            "views:",
            "  - type: table",
            f"    name: {self.text('texts', 'view_open')}",
            "    filters:",
            "      and:",
            *not_final,
            "    order:",
            *order,
            "    groupBy:",
            f"      property: {status}",
            "      direction: ASC",
            "  - type: table",
            f"    name: {self.text('texts', 'view_all')}",
            "    order:",
            *order,
            "",
        ])

    def merge_property_types(self) -> bool:
        """Adds the property types of the task fields to .obsidian/types.json, without changing existing ones
        (see _notes.merge_property_types)."""
        return merge_property_types(self.root, {self.field(key): kind for key, kind in PROPERTY_TYPES.items()})

    def render(self) -> list[str]:
        """Regenerates the status note (always) and creates the template and the base when they are missing."""
        done = []
        states_path = self.root / f"{self.text('names', 'states_note')}.md"
        states_path.write_text(self.states_note())
        done.append(f"wrote {states_path.relative_to(self.root)}")
        template = self.template_note()
        if not template.path.exists():
            template.save()
            done.append(f"created {template.path.relative_to(self.root)}")
        base_path = self.root / f"{self.text('names', 'tasks_base')}.base"
        if not base_path.exists():
            base_path.write_text(self.base_file())
            done.append(f"created {base_path.relative_to(self.root)}")
        if self.merge_property_types():
            done.append("added the property types to .obsidian/types.json")
        found = [item for item in (self.ensure_catalog(key) for key in ("contacts", "projects")) if item]
        if found and found[0][0].refresh():  # every catalog is ensured first, then all are refreshed
            done.append("updated the indexes of the catalogs")
        # After a workflow change, some tasks may have a status that no longer exists
        orphans = [f"{task.name} ({self.get(task, 'status')})" for task in self.tasks()
                   if self.get(task, "status") not in self.workflow.states]
        if orphans:
            done.append("warning: these tasks have a status that isn't in the workflow, move them with set-status: "
                        + "; ".join(orphans))
        return done

    # Session context

    def context(self, cwd: Path) -> list[str]:
        """Two or three lines: open tasks by status, the ones due soon and the ones of the current project."""
        tasks = self.tasks()
        open_tasks = [task for task in tasks if self.is_open(task)]
        review = self.review_line()
        if not open_tasks:
            return ["No open tasks."] + review + self.current_project_lines(cwd, [])
        counts = [f"{sum(1 for task in open_tasks if self.get(task, 'status') == state)} {state}"
                  for state in self.workflow.states if any(self.get(task, "status") == state for task in open_tasks)]
        lines = [f"{len(open_tasks)} open tasks ({', '.join(counts)})."]
        limit = (vault_today(self.root) + timedelta(days=DUE_SOON_DAYS)).isoformat()
        due = sorted((task for task in open_tasks if str(self.get(task, "due_date") or "9999") <= limit),
                     key=lambda task: str(self.get(task, "due_date")))
        if due:
            lines.append("Due soon: " + "; ".join(f"{task.name} ({self.get(task, 'due_date')})" for task in due[:3]) + ".")
        return lines + review + self.current_project_lines(cwd, open_tasks)

    def review_line(self) -> list[str]:
        """For the session context: the tasks edited by hand that need the user (the valid edits are accepted)."""
        try:
            found = [line for line in self.check() if not line.startswith("without ")]
        except (TaskError, NoteError, CatalogError, SystemsError, OSError):
            return []
        if not found:
            return []
        names = ", ".join(line.split(":", 1)[0] for line in found[:5])
        return [f"Tasks edited outside Copilot that need review: {names}. Tell the user, and when they agree run "
                "`tasks.py check` to see what to fix (tasks:tasks skill)."]

    def current_project_lines(self, cwd: Path, open_tasks: list[Note]) -> list[str]:
        """The open tasks of the project Copilot was opened in, found by its repo or folder name in the catalog."""
        found = self.catalog_of("projects")
        if not found:
            return []
        catalogs, _ = found
        project = catalogs.current_project(cwd)
        if project is None:
            return []
        if project.term is None:
            if catalog_announcer(self.root) != SYSTEM_ID:
                return []
            hint = f'TASKS new-project "<name>" --from {to_stored_path(project.folder)} --description "<what it is>"'
            return [missing_project_line(catalogs, project, hint)]
        names = catalogs.names_of(project.term)
        mine = [task for task in open_tasks if {fold(name) for name in self.links(task, "projects")} & names]
        if not mine:
            return []
        shown = "; ".join(f"{task.name} ({self.get(task, 'status')})" for task in mine[:5])
        return [f"Tasks of the current project ({project.term.stem}): {shown}."]


# --- Output --------------------------------------------------------------------------------------

def task_summary(book: TaskBook, note: Note) -> dict:
    """The fields of a task by their canonical name, plus its path."""
    data = {key: note.frontmatter.get(book.field(key)) for key in TASK_FIELDS}
    return {"name": note.name, "path": str(note.path), **data}


def print_tasks(book: TaskBook, notes: list[Note]) -> None:
    rows = [[style.paint(note.name, "bold"), str(book.get(note, "status") or ""), str(book.get(note, "priority") or ""),
             str(book.get(note, "due_date") or ""), style.muted(str(book.get(note, "description") or ""))]
            for note in notes]
    print(style.table(rows) if rows else style.muted("  no tasks"))


def print_task(book: TaskBook, note: Note) -> None:
    print(style.title(note.name))
    for key in TASK_FIELDS:
        value = note.frontmatter.get(book.field(key))
        if value not in (None, "", []):
            print(style.label(book.field(key), ", ".join(value) if isinstance(value, list) else str(value)))
    print(style.label("file", to_stored_path(note.path)))


def output(data, as_json: bool, printer) -> None:
    """JSON for the skills, or the human-readable form."""
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        printer()


# --- Commands ------------------------------------------------------------------------------------

def command_list(book: TaskBook, args: argparse.Namespace) -> None:
    notes = book.tasks()
    if args.open:
        notes = [note for note in notes if book.is_open(note)]
    if args.status:
        notes = [note for note in notes if book.get(note, "status") in args.status]
    if args.project:
        notes = [note for note in notes if book.links_to(note, "projects", "projects", "project", args.project)]
    if args.contact:
        notes = [note for note in notes if book.links_to(note, "contacts", "contacts", "contact", args.contact)]
    if args.parent:
        parent = book.find(args.parent)
        notes = [note for note in notes if parent.name in book.links(note, "parent")]
    notes.sort(key=lambda note: (not book.is_open(note), -book.priority_rank(note), str(book.get(note, "id"))))
    output([task_summary(book, note) for note in notes], args.json, lambda: print_tasks(book, notes))


def command_new(book: TaskBook, args: argparse.Namespace) -> None:
    note = book.create_task(
        title=args.title, description=args.description, priority=args.priority, task_type=args.type, contacts=args.contact, projects=args.project,
        difficulty=args.difficulty, status=args.status, reason=args.reason, task_id=args.id, url=args.url, due=args.due,
        parent=args.parent, depends_on=args.depends_on, related=args.related, create_missing=args.create_missing,
    )
    output(task_summary(book, note), args.json, lambda: print(style.success(f"created {to_stored_path(note.path)}")))


def command_relations(book: TaskBook, args: argparse.Namespace) -> None:
    data = book.relations(book.find(args.ref))

    def show() -> None:
        print(style.title(data["task"]))
        for key in ("parent", "subtasks", "depends_on", "dependents", "related"):
            value = data[key]
            print(style.label(key, ", ".join(value) if isinstance(value, list) else str(value or "-")))

    output(data, args.json, show)


def command_order(book: TaskBook, args: argparse.Namespace) -> None:
    data = book.order(book.find(args.ref))

    def show() -> None:
        for index, item in enumerate(data, start=1):
            waiting = f"  waits for {', '.join(item['open_dependencies'])}" if item["open_dependencies"] else ""
            print(f"  {index}. {item['task']} ({item['status']}){style.muted(waiting)}")

    output(data, args.json, show)


def command_people(book: TaskBook, args: argparse.Namespace) -> None:
    """Contacts or projects with their description, aliases and own fields (not the ids and dates of the catalog)."""
    kind = "contact" if args.command == "contacts" else "project"
    notes = book.notes_of(args.command, kind)
    found = book.catalog_of(args.command)
    labels = found[0].labels if found else {}
    hidden = {FILE_CLASS, *(labels.get(key) for key in ("id", "catalog", "created", "modified", "metadata_modified"))}
    description_key, aliases_key = labels.get("description", "description"), labels.get("aliases", "aliases")
    data = []
    for note in notes:
        meta = note.frontmatter
        data.append({"name": note.name, "description": meta.get(description_key) or "",
                     "aliases": [str(alias) for alias in meta.get_list(aliases_key)],
                     **{key: meta.get(key) for key in meta.keys() if key not in hidden | {description_key, aliases_key}}})

    def show() -> None:
        if not data:
            print(style.muted("  none"))
        for row in data:
            aliases = f" (aliases: {', '.join(row['aliases'])})" if row["aliases"] else ""
            print(f"  {row['name']}{aliases}: {row['description'] or '-'}")
    output(data, args.json, show)


def hook_post_edit(data: dict) -> None:
    """PostToolUse (Edit/Write): remembers a task note Copilot edited, to date it at the end of the turn."""
    book = TaskBook(load_instance(SYSTEM_ID, None))
    folder = book.folder("tasks")
    remember_edit(SYSTEM_ID, data, lambda path: within(path, folder))


def hook_stop(data: dict) -> None:
    """Stop: reviews the tasks Copilot edited during the turn (dates them, or leaves them pending for check)."""
    paths = take_edits(SYSTEM_ID, data)
    if not paths:
        return
    book = TaskBook(load_instance(SYSTEM_ID, None))
    if not book.reviews:
        return
    tasks = book.tasks()
    for task in tasks:
        if task.path.resolve() in {path.resolve() for path in paths} and not book.tracker.is_recorded(task.path):
            book.review(task, tasks)


def run(args: argparse.Namespace) -> None:
    """Runs the chosen command on the tasks instance."""
    if args.command == "hook":
        try:
            data = json.loads(sys.stdin.read() or "{}")
            (hook_post_edit if args.event == "post-edit" else hook_stop)(data)
        except Exception as error:  # noqa: BLE001 - a hook must never break the session
            print(f"tasks hook {args.event} failed: {error}", file=sys.stderr)
        return
    book = TaskBook(load_instance(SYSTEM_ID, args.path))
    command = args.command
    if command == "new":
        command_new(book, args)
    elif command == "show":
        note = book.find(args.ref)
        output({**task_summary(book, note), "relations": book.relations(note)}, args.json, lambda: print_task(book, note))
    elif command == "find":
        wanted = args.text.lower()
        notes = [note for note in book.tasks() if wanted in note.name.lower() or wanted in str(book.get(note, "id")).lower()
                 or wanted in str(book.get(note, "description") or "").lower()]
        output([task_summary(book, note) for note in notes], args.json, lambda: print_tasks(book, notes))
    elif command == "list":
        command_list(book, args)
    elif command == "set-status":
        note = book.find(args.ref)
        if args.record:
            print(style.success(f"{note.name}: {book.record_status(note, args.reason)} (logged)"))
        elif not args.to:
            raise TaskError("give the new status with --to, or --record for a status already changed by hand")
        else:
            book.set_status(note, args.to, args.reason)
            print(style.success(f"{note.name}: {args.to}"))
    elif command == "check":
        found = book.check(args.accept)
        if found:
            print("\n".join(found))
    elif command == "touch":
        note = book.find(args.ref)
        problems = book.review(note)
        if problems:
            raise TaskError(f"{note.name}: " + "; ".join(problems))
        print(style.success(f"{note.name}: reviewed"))
    elif command == "set-personal-status":
        note = book.find(args.ref)
        book.set_personal_status(note, args.to)
        print(style.success(f"{note.name}: {book.field('personal_status')} = {args.to or '(none)'}"))
    elif command == "set":
        note = book.find(args.ref)
        pairs = dict(pair.partition("=")[::2] for pair in args.assignments)
        for change in book.set_fields(note, pairs, args.create_missing):
            print(style.success(f"{note.name}: {change}"))
    elif command == "relations":
        command_relations(book, args)
    elif command == "order":
        command_order(book, args)
    elif command in ("contacts", "projects"):
        command_people(book, args)
    elif command == "new-contact":
        note = book.create_contact(args.name, args.company, args.role, args.description, args.alias)
        print(style.success(f"created {to_stored_path(note.path)}"))
    elif command == "new-project":
        note = book.create_project(args.name, resolve(args.source) if args.source else None, args.repository,
                                   args.description, args.alias)
        print(style.success(f"created {to_stored_path(note.path)}"))
    elif command == "states":
        print(book.workflow.mermaid() if args.mermaid else book.states_note())
    elif command == "render":
        for line in book.render():
            print(style.success(line))
    elif command == "context":
        print("\n".join(book.context(resolve(args.cwd))))


def parse_args() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--path", help="tasks instance (default: the registered one)")
    common.add_argument("--json", action="store_true", help="JSON output")
    parser = argparse.ArgumentParser(description="Task notes of the tasks system (used by Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)

    new = commands.add_parser("new", parents=[common], help="create a task")
    new.add_argument("--title", required=True)
    new.add_argument("--description", required=True, help="one line: what the task is about")
    new.add_argument("--priority", required=True)
    new.add_argument("--type", required=True, help="task type")
    new.add_argument("--contact", action="append", default=[], required=True)
    new.add_argument("--project", action="append", default=[])
    new.add_argument("--difficulty")
    new.add_argument("--status")
    new.add_argument("--reason")
    new.add_argument("--id", help="external id; without it, a local one is generated")
    new.add_argument("--url")
    new.add_argument("--due", help="YYYY-MM-DD")
    new.add_argument("--parent")
    new.add_argument("--depends-on", action="append", default=[])
    new.add_argument("--related", action="append", default=[])
    new.add_argument("--create-missing", action="store_true", help="create contacts and projects that don't exist")

    for name in ("show", "relations", "order"):
        commands.add_parser(name, parents=[common]).add_argument("ref")
    commands.add_parser("find", parents=[common]).add_argument("text")
    listing = commands.add_parser("list", parents=[common])
    listing.add_argument("--open", action="store_true")
    listing.add_argument("--status", action="append")
    listing.add_argument("--project")
    listing.add_argument("--contact")
    listing.add_argument("--parent")

    status = commands.add_parser("set-status", parents=[common])
    status.add_argument("ref")
    status.add_argument("--to")
    status.add_argument("--record", action="store_true", help="log a status already changed by hand")
    status.add_argument("--reason", required=True)
    personal = commands.add_parser("set-personal-status", parents=[common])
    personal.add_argument("ref")
    personal.add_argument("--to", required=True)
    setter = commands.add_parser("set", parents=[common])
    setter.add_argument("ref")
    setter.add_argument("assignments", nargs="+", metavar="FIELD=VALUE")
    setter.add_argument("--create-missing", action="store_true")

    commands.add_parser("contacts", parents=[common])
    commands.add_parser("projects", parents=[common])
    contact = commands.add_parser("new-contact", parents=[common])
    contact.add_argument("name")
    contact.add_argument("--company", default="")
    contact.add_argument("--role", default="")
    contact.add_argument("--description", default="", help="one line for the catalog index")
    contact.add_argument("--alias", action="append", default=[], help="another way to write the name (repeatable)")
    project = commands.add_parser("new-project", parents=[common])
    project.add_argument("name")
    project.add_argument("--from", dest="source", default="", help="the project's code folder")
    project.add_argument("--repository", default="")
    project.add_argument("--description", default="", help="one line for the catalog index")
    project.add_argument("--alias", action="append", default=[], help="another way to write the name (repeatable)")

    states = commands.add_parser("states", parents=[common])
    states.add_argument("--mermaid", action="store_true")
    commands.add_parser("render", parents=[common])
    check = commands.add_parser("check", parents=[common])
    check.add_argument("--accept", action="store_true", help="take every task as it is")
    commands.add_parser("touch", parents=[common]).add_argument("ref")
    context = commands.add_parser("context", parents=[common])
    context.add_argument("--cwd", default=os.getcwd())
    hook = commands.add_parser("hook")
    hook.add_argument("event", choices=["post-edit", "stop"])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run(args)
    except (TaskError, NoteError, SystemsError, CatalogError) as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
