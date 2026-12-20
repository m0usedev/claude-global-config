---
name: today
description: Open or create the user's logbook note for today, carrying over what was left pending, and keep it during the day. Adds items to today's checklist, small tasks that come up, journal entries and links to the tasks worked on, and turns a small task that grows into a real task. Use when the user asks for today's note or logbook, says what they will do today, mentions something that came up, asks to note something down for today, or starts their working day.
---

# Today's logbook

`LOGBOOK` = `python3 ~/.copilot/systems/logbook/scripts/logbook.py`. `TASKS` = `python3 ~/.copilot/systems/tasks/scripts/tasks.py` (only if the tasks system is installed). If you haven't read the instance's `.claude/CLAUDE.md` in this session, read it. Write the notes in the instance's language. Every command accepts `--date YYYY-MM-DD` for another day.

## 1. Open the day

Run `LOGBOOK today --json`. It creates the note if it doesn't exist, with the items left from the previous day in the checklist, and returns its path, the carried items and whether the previous day was closed.

- If the previous day wasn't closed, offer to close it first (logbook:close with its `--date`). Its unticked items were carried over anyway.
- Show the user the day's checklist. If they want to plan the day, propose items: the open tasks due soon or in progress (`TASKS list --open --json`) and what was carried over. Add them in priority order with `LOGBOOK add "<text>" [--task <id>]`.

## 2. During the day

| What happens | What to do |
|---|---|
| Something to do today | `LOGBOOK add "<text>" [--task <id>]` |
| An item gets done | `LOGBOOK done "<part of its text>"` |
| A small, isolated task comes up | `LOGBOOK micro "<title>" --definition "<what it is>"`. Write how it was done under its execution heading, directly in the note. Tick it with `LOGBOOK done "<title>"` |
| A decision, a problem, something finished | `LOGBOOK log "<text>" [--task <id>]` adds a timed entry to the journal. Longer text can be written directly in the journal section |

`--task` links the entry to the task and adds the task and its projects to the day's properties. That way each task knows which days it was worked on, and how long it took. Use it whenever an item or entry is about a task.

`--project <p>` and `--contact <c>` (repeatable, on `add`, `log` and `micro`) link work that has no task, such as a meeting, a call or a review, to a project or a person of the shared catalogs: they go in the day's properties and as links at the end of the line. Use them when the entry is about a project or someone and there is no task. A name can be an alias ("Ana" for "Ana López"). If it isn't in the catalog, the command stops: ask the user whether to create it, then `python3 ~/.copilot/scripts-tools/internal/notes.py catalog add <catalog> "<name>" --description "<one line>" [--alias <short name>]` and retry. Times are the vault's (its `timezone` option).

If a small task grows (more than a day, needs analysis, involves other people), propose turning it into a task:

```bash
LOGBOOK promote "<title>" --description "<one line>" --priority <p> --type <t> --contact "<c>" [--project "<p>"] [--create-missing]
```

Ask for the missing fields as tasks:new does; write the description yourself from the small task's definition. The small task's definition becomes the task's summary, and the day links to the new task.

## 3. Save

If the instance's `history` is `claude-commits`, save the changes at moments that matter:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py snapshot logbook -m "<date>: <what changed>"
```
