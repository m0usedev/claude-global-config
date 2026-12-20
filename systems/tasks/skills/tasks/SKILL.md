---
name: tasks
description: Work with the user's tasks system as a whole. List and search tasks, show what is open, due soon or blocked, change a task's status or fields, show subtasks, dependencies and the development order, show the status workflow in use, manage contacts and projects, and change the options (priorities, types, areas, workflow). Use when the user asks which tasks they have or what to do next, to change the status, priority or due date of a task, to link tasks, about contacts or projects of their tasks, or how the statuses work.
---

# The tasks system

`TASKS` = `python3 ~/.copilot/systems/tasks/scripts/tasks.py`. `SYSTEMS` = `python3 ~/.copilot/scripts-tools/internal/systems.py`. If you haven't read the instance's `.claude/CLAUDE.md` in this session, read it. Talk to the user in their language. Write notes in the instance's language.

## Commands

| Need | Command |
|---|---|
| Open tasks, filtered | `TASKS list --open [--status S] [--project P] [--contact C] [--parent REF] --json` |
| Search | `TASKS find <text> --json` (title, description and id) |
| One task | `TASKS show <ref> --json` (fields and relations) |
| Status | `TASKS set-status <ref> --to <status> --reason "<why>"`; a status the user already changed by hand: `TASKS set-status <ref> --record --reason "<why>"` |
| Personal status | `TASKS set-personal-status <ref> --to "<value>"` (empty clears it) |
| Other fields | `TASKS set <ref> description="<one line>" priority=<p> due_date=YYYY-MM-DD parent=<ref> depends_on=<ref>,<ref> related=<ref> projects=<p> contacts=<c>` |
| Relations | `TASKS relations <ref>` |
| Development order | `TASKS order <ref>` |
| Contacts and projects | `TASKS contacts`, `TASKS projects` (name, description, aliases and own fields), `TASKS new-contact "<name>" [--company C] [--role R] --description "<who they are>" [--alias A]...`, `TASKS new-project "<name>" [--from <code folder>] [--repository owner/repo] --description "<what it is>" [--alias A]...` (`--from` saves the folder's repo and, if it is named differently, the folder name as an alias: that is how every machine recognises the project, since terms keep no paths). They are terms of the shared catalogs of the vault (`Catálogo/Contactos`, `Catálogo/Proyectos` or their translation), the same ones docs notes link to: always give a one-line description, it is what the catalog index shows. An alias (another way to write the name) resolves to its term everywhere, filters included. To change a description or the aliases of an existing one: `python3 ~/.copilot/scripts-tools/internal/notes.py catalog set <catalog> <name> description="..." aliases=a,b`; to rename it with every link: `notes.py catalog rename <catalog> <old> <new>`. |
| Workflow | `TASKS states` (text) or `TASKS states --mermaid` |
| Edits by hand | `TASKS check` (problems and tasks without a description; nothing when all is right), `TASKS touch <ref>` (take a task as reviewed) |

A ref is an id, part of the title or a path. Always go through these commands for statuses, fields and relations: they validate the values and keep the history. The content of the sections is written directly in the note.

## Edits by hand

The user may edit tasks in Obsidian. TASKS compares each task with its reviewed version (recorded in the vault, shared through its git) before changing it, at the session start and when a turn ends, and accepts on its own what is valid: the dates `modified` / `metadata_modified` take the date of the edit, an alias becomes the term's name. It only reports what needs the user: a status changed without its history line (ask why, then `set-status --record`) and values that aren't valid (fix them with the user through `TASKS set`). Created, modified and end dates carry the time, in the vault's time zone; the due date is a day.

## Statuses

- **Every change needs a reason.** Propose the status and the reason, and apply them after the user's OK. If the workflow doesn't allow the change, the command says which changes are allowed. Explain that, don't force it.
- **The personal status is the user's own**, outside the workflow of the task's origin ("waiting for an answer", "for tomorrow"…). New values are remembered.
- **To show the workflow**, give the Mermaid diagram from `TASKS states --mermaid` in a `mermaid` code block, or point to the status note of the instance.

## Relations and order

- `parent`: the bigger task this one belongs to. Subtasks are found through it and can have their own subtasks.
- `depends_on`: tasks that must be done before this one. It defines the development order, independently of the due dates, and works between tasks with different parents or none.
- `related`: related tasks with no order.
- `TASKS order <ref>`: the order in which to do the subtasks of a task, or the dependency chain of a task without subtasks. Between tasks that are free to start, higher priority comes first. It reports cycles.

"What should I do next?": combine the open tasks, those due soon (`due_date`), the priorities and the order of their dependencies, and propose two or three with the reason.

## Options

Run `SYSTEMS status tasks --json` to see the current options. To change them:

```bash
SYSTEMS configure tasks --option priorities="low,medium,high" --dry-run
```

- `workflow=<free|simple|kanban>` or `workflow=@<file.json>`. A custom workflow is a JSON file in the scratchpad with `mode` (`flow` or `free`), `states`, `initial`, `final` and `transitions` (status → list of statuses).
- `areas=...`, `task_types=...` and `difficulties=...` are lists separated by commas. The first difficulty means "not decided".

Show the dry run, apply it after the user's OK, and handle the warnings. After a workflow change, the tasks whose status no longer exists are listed: move each one with `set-status`, agreeing the new status with the user. The language can't be changed this way.

## After changes

If the instance's `history` is `claude-commits`: `SYSTEMS snapshot tasks -m "<what changed>"`.
