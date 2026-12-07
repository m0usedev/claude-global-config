#!/usr/bin/env python3
"""
Task notes of the tasks system: create them, find and list them, change their status, fields and relations,
and generate the files that depend on the options (status diagram, template note, Bases view, property types).

Copilot runs it from the tasks skills. Standard library only.

Usage (every command accepts --path INSTANCE; without it, the registered tasks instance is used):
  tasks.py new --title T --priority P --type X --contact C [--contact C2] [--project P]... [--difficulty D]
               [--status S --reason R] [--id ID] [--url URL] [--due YYYY-MM-DD] [--parent REF]
               [--depends-on REF]... [--related REF]... [--create-missing] [--json]
  tasks.py show REF [--json]              fields and relations of a task (REF: id, title or path)
  tasks.py find TEXT [--json]             tasks whose id or title contains TEXT
  tasks.py list [--open] [--status S]... [--project P] [--contact C] [--parent REF] [--json]
  tasks.py set-status REF --to S --reason R
  tasks.py set-personal-status REF --to S   (empty S clears it; new values are added to the list)
  tasks.py set REF FIELD=VALUE...         priority, difficulty, task_type, due_date, url, parent,
                                          projects, contacts, depends_on, related (lists: comma separated)
  tasks.py relations REF [--json]         parent, subtasks, dependencies, dependents and related tasks
  tasks.py order REF [--json]             development order of the subtasks (or of the dependency chain)
  tasks.py contacts | projects [--json]
  tasks.py new-contact NAME [--company C] [--role R]
  tasks.py new-project NAME [--local-path DIR] [--repository OWNER/REPO]
  tasks.py states [--mermaid]             the status workflow in use
  tasks.py render                         regenerate the status note; create the template and the base if missing
  tasks.py context --cwd DIR              short summary for the session context
"""

import os
import sys

# The shared modules (_frontmatter, _notes, _systems...) live in ~/.copilot/scripts-tools/tools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import _style as style
from _frontmatter import Frontmatter
from _notes import Note, NoteError, body_link, find_notes, linked_names, safe_filename, uses_markdown_links, vault_of, within
from _paths import resolve, to_stored_path
from _systems import Instance, SystemsError, load_instance

SYSTEM_ID = "tasks"
FILE_CLASS = "fileClass"
ALIASES = "aliases"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Canonical fields of a task note, in the order they are written
TASK_FIELDS = ("id", "priority", "status", "status_reason", "personal_status", "difficulty", "task_type",
               "due_date", "end_date", "created", "projects", "contacts", "url", "parent", "depends_on", "related")
LIST_FIELDS = {"projects", "contacts", "depends_on", "related"}
TASK_LINK_FIELDS = {"parent", "depends_on", "related"}
SETTABLE_FIELDS = {"priority", "difficulty", "task_type", "due_date", "url", "parent", "projects", "contacts",
                   "depends_on", "related"}
# Fields validated against an option list of the instance
CHOICE_OPTIONS = {"priority": "priorities", "difficulty": "difficulties", "task_type": "task_types"}
PROPERTY_TYPES = {"due_date": "date", "end_date": "date", "created": "date", "projects": "multitext",
                  "contacts": "multitext", "depends_on": "multitext", "related": "multitext"}
DUE_SOON_DAYS = 7


class TaskError(Exception):
    """A task operation can't be done with the data given (unknown task, invalid value, forbidden status change...)."""


def today() -> str:
    return date.today().isoformat()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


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
        # Links in the body of the notes follow the vault's format; properties always use wikilinks
        self.markdown = uses_markdown_links(vault_of(self.root, self.root))

    # Labels and folders

    def field(self, key: str) -> str:
        return self.instance.label("fields", key)

    def text(self, group: str, key: str) -> str:
        return self.instance.label(group, key)

    def folder(self, key: str) -> Path:
        return self.root / self.text("folders", key)

    # Reading notes

    def notes_of(self, folder_key: str, class_key: str) -> list[Note]:
        """Notes of a folder whose fileClass is the one of `class_key` (task, contact, project)."""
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
        """A contact or project note by name (case-insensitive), or None if there is none."""
        wanted = name.strip().lower().removeprefix("[[").removesuffix("]]")
        return next((note for note in self.notes_of(folder_key, class_key) if note.name.lower() == wanted), None)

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

    def create_contact(self, name: str, company: str = "", role: str = "") -> Note:
        path = self.folder("contacts") / f"{safe_filename(name)}.md"
        if path.exists():
            raise TaskError(f"the contact {path.stem} already exists")
        frontmatter = Frontmatter.from_dict({self.field("company"): company or None, self.field("role"): role or None,
                                             FILE_CLASS: self.text("values", "contact")})
        note = Note(path, frontmatter, "")
        note.save()
        return note

    def create_project(self, name: str, local_path: str = "", repository: str = "") -> Note:
        path = self.folder("projects") / f"{safe_filename(name)}.md"
        if path.exists():
            raise TaskError(f"the project {path.stem} already exists")
        stored = to_stored_path(local_path) if local_path else None
        frontmatter = Frontmatter.from_dict({self.field("local_path"): stored, self.field("repository"): repository or None,
                                             FILE_CLASS: self.text("values", "project")})
        note = Note(path, frontmatter, "")
        note.save()
        return note

    # Creating a task

    def history_line(self, previous: str, current: str, reason: str) -> str:
        """A line of the history: `- 2026-11-23 10:15 · pendiente → en_curso · reason` (no previous status when created)."""
        change = f"{previous} → {current}" if previous else f"→ {current}"
        return f"- {now()} · {change} · {reason}"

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

    def create_task(self, title: str, priority: str, task_type: str, contacts: list[str], projects: list[str],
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
        remote_link = body_link(remote_name, self.text('texts', 'remote_link'), self.markdown) if url else ""
        values = {
            "id": task_id, "priority": priority, "status": status, "status_reason": reason, "personal_status": None,
            "difficulty": difficulty, "task_type": task_type, "due_date": due, "end_date": None, "created": today(),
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
        note = Note(path, frontmatter, self.task_body(remote_link, self.history_line("", status, reason)))
        note.save()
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
        current = str(self.get(note, "status") or "")
        self.workflow.check(current, target)
        note.frontmatter.set(self.field("status"), target)
        note.frontmatter.set(self.field("status_reason"), reason.strip())
        if target in self.workflow.final:
            note.frontmatter.set(self.field("end_date"), today())
        elif current in self.workflow.final:
            note.frontmatter.set(self.field("end_date"), None)
        self.append_history(note, self.history_line(current, target, reason.strip()))
        note.save()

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
        if value and value not in known:
            known.append(value)
            self.instance.save_config()
        note.save()

    def set_fields(self, note: Note, assignments: dict[str, str], create_missing: bool) -> list[str]:
        """Sets fields by their canonical name. Validates every value before changing the note. Returns what changed."""
        unknown = set(assignments) - SETTABLE_FIELDS
        if unknown:
            raise TaskError(f"can't set {', '.join(sorted(unknown))}. Fields: {', '.join(sorted(SETTABLE_FIELDS))}. "
                            "The status changes with set-status")
        tasks = self.tasks()
        new_values = {}
        for key, raw in assignments.items():
            raw = raw.strip()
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
        note.save()
        return [f"{self.field(key)} = {value}" for key, value in new_values.items()]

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
        frontmatter.set(self.field("created"), "{{date:YYYY-MM-DD}}")
        frontmatter.set(FILE_CLASS, self.text("values", "task"))
        history = f"- {{{{date:YYYY-MM-DD}}}} {{{{time:HH:mm}}}} · → {self.workflow.initial} · {self.text('texts', 'created_reason')}"
        path = self.folder("templates") / f"{self.text('names', 'task_template')}.md"
        return Note(path, frontmatter, self.task_body("", history))

    def base_file(self) -> str:
        """Obsidian Bases views of the tasks: the open ones grouped by status, and all of them."""
        status = self.field("status")
        task_class = self.text("values", "task")
        tasks_folder = self.text("folders", "tasks")
        columns = ["file.name"] + [self.field(key) for key in ("priority", "status", "status_reason", "due_date",
                                                                "projects", "contacts", "personal_status")]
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
        """Adds the property types of the task fields to .obsidian/types.json, without changing existing ones."""
        obsidian = self.root / ".obsidian"
        if not obsidian.is_dir():
            return False
        path = obsidian / "types.json"
        data = json.loads(path.read_text()) if path.exists() else {"types": {}}
        types = data.setdefault("types", {})
        missing = {self.field(key): kind for key, kind in PROPERTY_TYPES.items() if self.field(key) not in types}
        if not missing:
            return False
        types.update(missing)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        return True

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
        if not open_tasks:
            return ["No open tasks."]
        counts = [f"{sum(1 for task in open_tasks if self.get(task, 'status') == state)} {state}"
                  for state in self.workflow.states if any(self.get(task, "status") == state for task in open_tasks)]
        lines = [f"{len(open_tasks)} open tasks ({', '.join(counts)})."]
        limit = (date.today() + timedelta(days=DUE_SOON_DAYS)).isoformat()
        due = sorted((task for task in open_tasks if str(self.get(task, "due_date") or "9999") <= limit),
                     key=lambda task: str(self.get(task, "due_date")))
        if due:
            lines.append("Due soon: " + "; ".join(f"{task.name} ({self.get(task, 'due_date')})" for task in due[:3]) + ".")
        for project in self.notes_of("projects", "project"):
            local = project.frontmatter.get(self.field("local_path"))
            if local and within(cwd, resolve(str(local))):
                mine = [task for task in open_tasks if project.name in self.links(task, "projects")]
                if mine:
                    shown = "; ".join(f"{task.name} ({self.get(task, 'status')})" for task in mine[:5])
                    lines.append(f"Tasks of the current project ({project.name}): {shown}.")
        return lines


# --- Output --------------------------------------------------------------------------------------

def task_summary(book: TaskBook, note: Note) -> dict:
    """The fields of a task by their canonical name, plus its path."""
    data = {key: note.frontmatter.get(book.field(key)) for key in TASK_FIELDS}
    return {"name": note.name, "path": str(note.path), **data}


def print_tasks(book: TaskBook, notes: list[Note]) -> None:
    rows = [[style.paint(note.name, "bold"), str(book.get(note, "status") or ""), str(book.get(note, "priority") or ""),
             str(book.get(note, "due_date") or "")] for note in notes]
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
        notes = [note for note in notes if any(args.project.lower() == name.lower() for name in book.links(note, "projects"))]
    if args.contact:
        notes = [note for note in notes if any(args.contact.lower() == name.lower() for name in book.links(note, "contacts"))]
    if args.parent:
        parent = book.find(args.parent)
        notes = [note for note in notes if parent.name in book.links(note, "parent")]
    notes.sort(key=lambda note: (not book.is_open(note), -book.priority_rank(note), str(book.get(note, "id"))))
    output([task_summary(book, note) for note in notes], args.json, lambda: print_tasks(book, notes))


def command_new(book: TaskBook, args: argparse.Namespace) -> None:
    note = book.create_task(
        title=args.title, priority=args.priority, task_type=args.type, contacts=args.contact, projects=args.project,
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
    kind = "contact" if args.command == "contacts" else "project"
    notes = book.notes_of(args.command, kind)
    data = [{"name": note.name, **{key: note.frontmatter.get(key) for key in note.frontmatter.keys() if key != FILE_CLASS}}
            for note in notes]
    output(data, args.json, lambda: print("\n".join(f"  {note.name}" for note in notes) or style.muted("  none")))


def run(args: argparse.Namespace) -> None:
    """Runs the chosen command on the tasks instance."""
    book = TaskBook(load_instance(SYSTEM_ID, args.path))
    command = args.command
    if command == "new":
        command_new(book, args)
    elif command == "show":
        note = book.find(args.ref)
        output({**task_summary(book, note), "relations": book.relations(note)}, args.json, lambda: print_task(book, note))
    elif command == "find":
        wanted = args.text.lower()
        notes = [note for note in book.tasks() if wanted in note.name.lower() or wanted in str(book.get(note, "id")).lower()]
        output([task_summary(book, note) for note in notes], args.json, lambda: print_tasks(book, notes))
    elif command == "list":
        command_list(book, args)
    elif command == "set-status":
        note = book.find(args.ref)
        book.set_status(note, args.to, args.reason)
        print(style.success(f"{note.name}: {args.to}"))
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
        note = book.create_contact(args.name, args.company, args.role)
        print(style.success(f"created {to_stored_path(note.path)}"))
    elif command == "new-project":
        note = book.create_project(args.name, args.local_path, args.repository)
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
    status.add_argument("--to", required=True)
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
    project = commands.add_parser("new-project", parents=[common])
    project.add_argument("name")
    project.add_argument("--local-path", default="")
    project.add_argument("--repository", default="")

    states = commands.add_parser("states", parents=[common])
    states.add_argument("--mermaid", action="store_true")
    commands.add_parser("render", parents=[common])
    context = commands.add_parser("context", parents=[common])
    context.add_argument("--cwd", default=os.getcwd())
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run(args)
    except (TaskError, NoteError, SystemsError) as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
