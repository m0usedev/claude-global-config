#!/usr/bin/env python3
"""
Day notes of the logbook system: create today's note carrying over what was left pending, add tasks, small tasks
and journal entries, turn a small task into a task of the tasks system, and close the day.

Copilot runs it from the logbook skills. Standard library only.

Usage (every command accepts --path INSTANCE and --date YYYY-MM-DD; by default, the registered instance and today):
  logbook.py today [--json]                 open today's note, creating it if needed (carries over pending items)
  logbook.py add TEXT [--task REF] [--project P]... [--contact C]...
                                            add an item to the day's checklist (REF: a task of the tasks system;
                                            P and C: terms of the shared catalogs, also by an alias)
  logbook.py log TEXT [--task REF] [--project P]... [--contact C]...
                                            add a timed entry to the journal
  logbook.py micro TITLE [--definition T] [--project P]... [--contact C]...
                                            add a small task: a checklist item and its own section
  logbook.py promote TITLE --description D --priority P --type X --contact C [--project P]... [--create-missing]
                                            turn a small task into a task of the tasks system
  logbook.py done TEXT                      tick the first unticked item that contains TEXT
  logbook.py pending [--json]               unticked items of the day
  logbook.py close --summary S [--content ITEM]... [--pending "ITEM — REASON"]...
                                            write the closing of the day and mark it closed
  logbook.py render                         create the Bases view if missing and add the property types
  logbook.py context --cwd DIR              short summary for the session context

--project and --contact link the day to a project or a person without a task (a meeting, a review, a call): they go
in the day's properties and, as links, in the line. They must exist in the catalogs (create them with
notes.py catalog add after asking the user). Days and times are the vault's (the timezone option).
"""

import os
import sys

# The shared modules (_frontmatter, _notes, _systems...) live in ~/.copilot/scripts-tools/tools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "scripts-tools", "tools"))

import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path

import _style as style
import _systems
from _dates import now as vault_now, today as vault_today
from _frontmatter import Frontmatter
from _notes import (CHECKBOX, Note, NoteError, checkboxes, find_notes, heading_link, linked_names,
                    merge_property_types, note_link, vault_of)
from _shared_catalogs import CATALOG_SYSTEMS, CatalogError, Catalogs
from _paths import to_stored_path
from _systems import Instance, SystemsError, load_instance

SYSTEM_ID = "logbook"
TASKS_SYSTEM = "tasks"
FILE_CLASS = "fileClass"
DAY_FIELDS = ("date", "summary", "content", "tasks", "projects", "contacts", "closed")
PROPERTY_TYPES = {"date": "date", "content": "multitext", "tasks": "multitext", "projects": "multitext",
                  "contacts": "multitext", "closed": "checkbox"}
# Day properties that link catalog terms, and the catalog label that names their catalog
TERM_FIELDS = {"projects": "projects", "contacts": "contacts"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Marker added to an item carried over from a previous day: `↪ pending from [2026-11-22](../11/2026-11-22.md)`
CARRY_MARK = re.compile(r"\s*↪ .*$")


class LogbookError(Exception):
    """A logbook operation can't be done with the data given."""


def parse_date(text: str | None, root: Path) -> date:
    """The day given, or today in the vault's time zone."""
    if not text:
        return vault_today(root)
    if not DATE.match(text):
        raise LogbookError(f"dates are YYYY-MM-DD, not '{text}'")
    return date.fromisoformat(text)


class Logbook:
    """The logbook instance: where the day notes live, their labels and the operations on them."""

    def __init__(self, instance: Instance):
        self.instance = instance
        self.root = instance.path
        self.vault = vault_of(self.root, self.root)

    def field(self, key: str) -> str:
        return self.instance.label("fields", key)

    def has_field(self, key: str) -> bool:
        return key in self.instance.config.get("labels", {}).get("fields", {})

    def text(self, group: str, key: str) -> str:
        return self.instance.label(group, key)

    def heading(self, key: str) -> str:
        return self.text("headings", key)

    # Day notes

    def day_path(self, day: date) -> Path:
        """`<logbook>/2026/11/2026-11-23.md`: ISO names sort by date in any file explorer."""
        return self.root / self.text("folders", "logbook") / f"{day:%Y}" / f"{day:%m}" / f"{day.isoformat()}.md"

    def days(self) -> list[tuple[date, Path]]:
        """Every day note, oldest first. A day note is a note of the logbook folder named as a date."""
        found = []
        for path in find_notes(self.root / self.text("folders", "logbook")):
            if DATE.match(path.stem):
                found.append((date.fromisoformat(path.stem), path))
        return sorted(found)

    def previous_day(self, day: date) -> tuple[date, Note] | None:
        earlier = [(when, path) for when, path in self.days() if when < day]
        return (earlier[-1][0], Note.read(earlier[-1][1])) if earlier else None

    def new_day(self, day: date, carried: list[str]) -> Note:
        """A new day note: empty properties, the four sections and the carried items in the checklist."""
        values = {"date": day.isoformat(), "summary": None, "content": [], "tasks": [], "projects": [], "contacts": [],
                  "closed": False}
        frontmatter = Frontmatter()
        for key in DAY_FIELDS:
            if key != "contacts" or self.has_field("contacts"):
                frontmatter.set(self.field(key), values[key])
        frontmatter.set(FILE_CLASS, self.text("values", "day"))
        body = [f"# {self.heading('day_tasks')}", "", *carried, *([""] if carried else []),
                f"# {self.heading('microtasks')}", "", f"# {self.heading('journal')}", "",
                f"# {self.heading('closing')}", ""]
        return Note(self.day_path(day), frontmatter, "\n".join(body))

    def carry_over(self, previous: Note, previous_day: date, day: date) -> list[str]:
        """
        Items left from the previous day: the pending list of its closing or, if it wasn't closed, its unticked
        checklist items. Each one points to the day it comes from (only the latest one, not the whole chain).
        """
        closed = previous.frontmatter.get(self.field("closed")) is True
        section = self.heading("closing") if closed else self.heading("day_tasks")
        if not previous.has_section(section, level=1):
            return []
        link = note_link(previous.path, self.day_path(day), self.vault, self.vault, previous_day.isoformat())
        mark = f" ↪ {self.text('texts', 'carried')} {link}"
        return [f"- [ ] {CARRY_MARK.sub('', text)}{mark}"
                for ticked, text, indent in checkboxes(previous.section(section, level=1)) if not ticked and indent == 0]

    def open_day(self, day: date) -> tuple[Note, dict]:
        """Today's note, created if it doesn't exist. Also says whether the previous day was left open."""
        path = self.day_path(day)
        previous = self.previous_day(day)
        info = {"path": str(path), "created": False, "carried": [], "previous": None}
        if previous:
            previous_day, previous_note = previous
            closed = previous_note.frontmatter.get(self.field("closed")) is True
            pending = [text for ticked, text, _ in checkboxes(previous_note.section(self.heading("day_tasks"), level=1))
                       if not ticked] if previous_note.has_section(self.heading("day_tasks"), level=1) else []
            info["previous"] = {"date": previous_day.isoformat(), "path": str(previous_note.path),
                                "closed": closed, "unticked": len(pending)}
        if path.exists():
            return Note.read(path), info
        carried = self.carry_over(previous[1], previous[0], day) if previous else []
        note = self.new_day(day, carried)
        note.save()
        info.update(created=True, carried=carried)
        return note, info

    def existing_day(self, day: date) -> Note:
        path = self.day_path(day)
        if not path.exists():
            raise LogbookError(f"there is no note for {day.isoformat()}: open it first with `today`")
        return Note.read(path)

    # Links to tasks

    def task_info(self, ref: str) -> dict:
        """A task of the tasks system (its path, name and projects), found through its own script."""
        tasks = _systems.find_instance(TASKS_SYSTEM)
        if tasks is None:
            raise LogbookError("the tasks system is not installed on this machine")
        script = _systems.load_system(TASKS_SYSTEM).root / "scripts" / "tasks.py"
        result = subprocess.run([sys.executable, str(script), "show", ref, "--json", "--path", str(tasks.path)],
                                capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise LogbookError(result.stderr.strip() or f"task '{ref}' not found")
        return {**json.loads(result.stdout), **self.tasks_location(tasks)}

    @staticmethod
    def tasks_location(tasks: Instance) -> dict:
        """The vault of the tasks instance and its projects folder (named in the language it was installed in)."""
        return {"vault": str(vault_of(tasks.path, tasks.path)),
                "projects_folder": str(tasks.path / tasks.label("folders", "projects"))}

    def link_to(self, target: Path, target_vault: Path, from_note: Note, in_body: bool = False) -> str:
        """Link for a property (a wikilink in the same vault) or, with `in_body`, a standard Markdown link with the
        path relative to the note."""
        return note_link(target, from_note.path, target_vault, self.vault, in_property=not in_body)

    def add_task_links(self, note: Note, task: dict) -> str:
        """Adds the task (and its projects) to the day's properties. Returns the link to use in the text."""
        task_vault = Path(task["vault"])
        self.add_unique(note, "tasks", self.link_to(Path(task["path"]), task_vault, note))
        for project in task.get("projects") or []:
            for name in linked_names(project):
                project_path = Path(task["projects_folder"]) / f"{name}.md"
                self.add_unique(note, "projects", self.link_to(project_path, task_vault, note))
        return self.link_to(Path(task["path"]), task_vault, note, in_body=True)

    # Links to catalog terms

    def catalogs(self) -> Catalogs:
        """The shared catalogs of the vault, with the labels of the docs or tasks instance that uses them."""
        for system_id in CATALOG_SYSTEMS:
            labels = (_systems.read_instance_config(self.vault, system_id) or {}).get("labels", {})
            if labels.get("catalog"):
                return Catalogs(self.vault, labels["catalog"], descriptions=labels.get("catalog_descriptions"))
        raise LogbookError("--project and --contact need the shared catalogs: install docs or tasks in this vault")

    def add_term_links(self, note: Note, terms: dict[str, list[str]]) -> str:
        """
        Adds the catalog terms (by name or alias) to the day's properties. Returns their links for the text, or an
        empty text. A name that isn't in the catalog stops it before anything changes.
        """
        if not any(terms.values()):
            return ""
        catalogs = self.catalogs()
        found = []
        for key, names in terms.items():
            if names and not self.has_field(key):
                raise LogbookError(f"this logbook has no {key} field yet: apply its pending migration")
            catalog = catalogs.labels[TERM_FIELDS[key]]
            for name in names:
                try:
                    path = catalogs.resolve(catalog, name) if catalog in catalogs.types() else None
                except CatalogError:
                    path = None
                if path is None:
                    raise LogbookError(f"'{name}' is not in the {catalog} catalog: ask the user, and create it with "
                                       f'notes.py catalog add {catalog} "<name>" --description "..."')
                found.append((key, path))
        for key, path in found:
            self.add_unique(note, key, self.link_to(path, self.vault, note))
        return ", ".join(self.link_to(path, self.vault, note, in_body=True) for _, path in found)

    def add_unique(self, note: Note, key: str, value: str) -> None:
        values = note.frontmatter.get_list(self.field(key))
        if value in values:
            return
        if self.field(key) in note.frontmatter.keys():
            note.frontmatter.set(self.field(key), [*values, value])
            return
        # A day from before the field existed: it goes in its place among the day fields
        known = {self.field(name): name for name in DAY_FIELDS if self.has_field(name)}
        current = note.frontmatter.to_dict()
        ordered = Frontmatter()
        for name in DAY_FIELDS:
            label = self.field(name) if self.has_field(name) else None
            if label == self.field(key):
                ordered.set(label, [value])
            elif label in current:
                ordered.set(label, current[label])
        for label, existing in current.items():
            if label not in known:
                ordered.set(label, existing)
        note.frontmatter = ordered

    # Changing the day

    def add_item(self, note: Note, text: str, task_ref: str | None, terms: dict | None = None) -> str:
        links = self.add_term_links(note, terms or {})
        if task_ref:
            text = f"{self.add_task_links(note, self.task_info(task_ref))} {text}".strip()
        line = f"- [ ] {text}" + (f" ({links})" if links else "")
        note.append_to_section(self.heading("day_tasks"), [line], level=1)
        note.save()
        return line

    def log(self, note: Note, text: str, task_ref: str | None, terms: dict | None = None) -> str:
        links = self.add_term_links(note, terms or {})
        if task_ref:
            text = f"{self.add_task_links(note, self.task_info(task_ref))}: {text}"
        line = f"- {vault_now(self.root):%H:%M} — {text}" + (f" ({links})" if links else "")
        note.append_to_section(self.heading("journal"), [line], level=1)
        note.save()
        return line

    def micro(self, note: Note, title: str, definition: str, terms: dict | None = None) -> None:
        """A small task: an item in the checklist that points to its own section with its definition and execution."""
        if note.has_section(title, level=2):
            raise LogbookError(f"there is already a small task called '{title}' today")
        links = self.add_term_links(note, terms or {})
        note.append_to_section(self.heading("day_tasks"), [f"- [ ] {heading_link(title)}" + (f" ({links})" if links else "")],
                               level=1)
        definition_block = [f"### {self.heading('definition')}", "", *([definition.strip(), ""] if definition.strip() else [])]
        content = "\n".join([*definition_block, f"### {self.heading('execution')}"])
        note.append_section(title, level=2, content=content, after=self.heading("microtasks"))
        note.save()

    def promote(self, note: Note, title: str, task_args: list[str]) -> dict:
        """
        Turns a small task into a task of the tasks system: creates it with the small task's definition as its summary,
        points the checklist item to it and leaves a link in the small task's section.
        """
        if not note.has_section(title, level=2):
            raise LogbookError(f"there is no small task called '{title}' today")
        tasks = _systems.find_instance(TASKS_SYSTEM)
        if tasks is None:
            raise LogbookError("the tasks system is not installed on this machine")
        script = _systems.load_system(TASKS_SYSTEM).root / "scripts" / "tasks.py"
        command = [sys.executable, str(script), "new", "--title", title, "--json", "--path", str(tasks.path), *task_args]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise LogbookError(result.stderr.strip() or "the task could not be created")
        task = {**json.loads(result.stdout), **self.tasks_location(tasks)}

        # Copy the definition into the task's summary
        definition = note.section(self.heading("definition"), level=3, after=title)
        if definition:
            task_note = Note.read(Path(task["path"]))
            task_note.replace_section(tasks.label("headings", "summary"), definition, level=1)
            task_note.save()

        link = self.add_task_links(note, task)
        # The checklist item may still be a wikilink, written before the logbook used only Markdown links
        for small_task_link in (heading_link(title), f"[[#{title}|{title}]]"):
            note.body = note.body.replace(small_task_link, link)
        start, _ = note.section_range(title, level=2)
        lines = note.body.split("\n")
        note.body = "\n".join(lines[:start] + ["", f"> {self.text('texts', 'promoted')}: {link}"] + lines[start:])
        note.save()
        return task

    def tick(self, note: Note, text: str) -> str:
        """Ticks the first unticked item of the checklist that contains `text`."""
        start, end = note.section_range(self.heading("day_tasks"), level=1)
        lines = note.body.split("\n")
        for index in range(start, end):
            match = CHECKBOX.match(lines[index])
            if match and match.group(2) == " " and text.lower() in match.group(3).lower():
                lines[index] = lines[index].replace("- [ ]", "- [x]", 1)
                note.body = "\n".join(lines)
                note.save()
                return lines[index].strip()
        raise LogbookError(f"no unticked item contains '{text}'")

    def pending(self, note: Note) -> list[str]:
        return [text for ticked, text, _ in checkboxes(note.section(self.heading("day_tasks"), level=1)) if not ticked]

    def close(self, note: Note, summary: str, content: list[str], pending: list[str]) -> None:
        """
        Writes the closing: every unticked item has to be in `pending` with its reason (`item — reason`), so nothing
        is left unexplained. Then sets the summary, the content and closed.
        """
        unticked = self.pending(note)
        if unticked and not pending:
            raise LogbookError(f"{len(unticked)} items are unticked: pass each one with --pending \"item — reason\" "
                               f"(or tick it first): {'; '.join(unticked)}")
        closing = "\n".join(f"- [ ] {item}" for item in pending) if pending else self.text("texts", "nothing_pending")
        note.replace_section(self.heading("closing"), closing, level=1)
        note.frontmatter.set(self.field("summary"), summary.strip())
        if content:
            note.frontmatter.set(self.field("content"), content)
        note.frontmatter.set(self.field("closed"), True)
        note.save()

    # Generated files and context

    def base_file(self) -> str:
        """Obsidian Bases views of the days: all of them and the ones not closed."""
        columns = ["file.name"] + [self.field(key) for key in ("summary", "content", "tasks", "closed")]
        order = [f"      - {column}" for column in columns]
        return "\n".join([
            "filters:",
            "  and:",
            f"    - '{FILE_CLASS} == \"{self.text('values', 'day')}\"'",
            "views:",
            "  - type: table",
            f"    name: {self.text('texts', 'view_days')}",
            "    order:",
            *order,
            "  - type: table",
            f"    name: {self.text('texts', 'view_open')}",
            "    filters:",
            "      and:",
            f"        - '{self.field('closed')} != true'",
            "    order:",
            *order,
            "",
        ])

    def render(self) -> list[str]:
        done = []
        base = self.root / f"{self.text('names', 'base')}.base"
        if not base.exists():
            base.write_text(self.base_file())
            done.append(f"created {base.relative_to(self.root)}")
        wanted = {self.field(key): kind for key, kind in PROPERTY_TYPES.items() if self.has_field(key)}
        if merge_property_types(self.vault, wanted):
            done.append("added the property types to .obsidian/types.json")
        return done

    def context(self) -> list[str]:
        today = vault_today(self.root)
        lines = []
        path = self.day_path(today)
        lines.append(f"Today's note ({today.isoformat()}): {'exists' if path.exists() else 'not created yet'}.")
        previous = self.previous_day(today)
        if previous and previous[1].frontmatter.get(self.field("closed")) is not True:
            unticked = len(self.pending(previous[1])) if previous[1].has_section(self.heading("day_tasks"), level=1) else 0
            lines.append(f"The last day ({previous[0].isoformat()}) was not closed ({unticked} unticked items): "
                         "offer to close it with logbook:close.")
        return lines


# --- Commands --------------------------------------------------------------------------------------

def run(args: argparse.Namespace) -> None:
    """Runs the chosen command on the logbook instance."""
    book = Logbook(load_instance(SYSTEM_ID, args.path))
    day = parse_date(getattr(args, "date", None), book.root)
    terms = {"projects": getattr(args, "project", None) or [], "contacts": getattr(args, "contact", None) or []}
    command = args.command
    if command == "today":
        note, info = book.open_day(day)
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
        else:
            state = "created" if info["created"] else "exists"
            print(style.success(f"{to_stored_path(note.path)} ({state}, {len(info['carried'])} items carried over)"))
            if info["previous"] and not info["previous"]["closed"]:
                print(style.hint(f"the last day ({info['previous']['date']}) was not closed"))
    elif command == "add":
        print(style.success(book.add_item(book.existing_day(day), args.text, args.task, terms)))
    elif command == "log":
        print(style.success(book.log(book.existing_day(day), args.text, args.task, terms)))
    elif command == "micro":
        book.micro(book.existing_day(day), args.title, args.definition, terms)
        print(style.success(f"small task '{args.title}' added"))
    elif command == "promote":
        task_args = [arg for pair in (("--description", args.description), ("--priority", args.priority),
                                      ("--type", args.type)) for arg in pair]
        task_args += [arg for contact in args.contact for arg in ("--contact", contact)]
        task_args += [arg for project in args.project for arg in ("--project", project)]
        task_args += ["--create-missing"] if args.create_missing else []
        task = book.promote(book.existing_day(day), args.title, task_args)
        print(style.success(f"'{args.title}' is now the task {task['name']}"))
    elif command == "done":
        print(style.success(book.tick(book.existing_day(day), args.text)))
    elif command == "pending":
        items = book.pending(book.existing_day(day))
        print(json.dumps(items, indent=2, ensure_ascii=False) if args.json else "\n".join(f"  - {item}" for item in items)
              or style.muted("  nothing pending"))
    elif command == "close":
        book.close(book.existing_day(day), args.summary, args.content, args.pending)
        print(style.success(f"{day.isoformat()} closed"))
    elif command == "render":
        for line in book.render():
            print(style.success(line))
    elif command == "context":
        print("\n".join(book.context()))


def parse_args() -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--path", help="logbook instance (default: the registered one)")
    common.add_argument("--date", help="YYYY-MM-DD (default: today)")
    common.add_argument("--json", action="store_true", help="JSON output")
    parser = argparse.ArgumentParser(description="Day notes of the logbook system (used by Copilot).")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("today", parents=[common])
    terms = argparse.ArgumentParser(add_help=False)
    terms.add_argument("--project", action="append", default=[], help="a project of the catalog (repeatable)")
    terms.add_argument("--contact", action="append", default=[], help="a contact of the catalog (repeatable)")
    for name in ("add", "log"):
        command = commands.add_parser(name, parents=[common, terms])
        command.add_argument("text")
        command.add_argument("--task", help="a task of the tasks system (id, title or path)")
    micro = commands.add_parser("micro", parents=[common, terms])
    micro.add_argument("title")
    micro.add_argument("--definition", default="")
    promote = commands.add_parser("promote", parents=[common])
    promote.add_argument("title")
    promote.add_argument("--description", required=True, help="one line: what the task is about")
    promote.add_argument("--priority", required=True)
    promote.add_argument("--type", required=True)
    promote.add_argument("--contact", action="append", default=[], required=True)
    promote.add_argument("--project", action="append", default=[])
    promote.add_argument("--create-missing", action="store_true")
    commands.add_parser("done", parents=[common]).add_argument("text")
    commands.add_parser("pending", parents=[common])
    close = commands.add_parser("close", parents=[common])
    close.add_argument("--summary", required=True)
    close.add_argument("--content", action="append", default=[])
    close.add_argument("--pending", action="append", default=[], metavar="ITEM — REASON")
    commands.add_parser("render", parents=[common])
    context = commands.add_parser("context", parents=[common])
    context.add_argument("--cwd", default=os.getcwd())
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run(args)
    except (LogbookError, NoteError, SystemsError, CatalogError) as error:
        print(style.error(str(error)), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
