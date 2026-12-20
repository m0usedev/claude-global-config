## Logbook: $description

This folder is an instance of the `logbook` system of claude-global-config (`~/.copilot/systems/logbook`).
Notes are written in `$language`, field names and section titles included. Instance config: `.claude/systems/logbook.json`.
Work here through the skills logbook:today and logbook:close, and the script
`python3 ~/.copilot/systems/logbook/scripts/logbook.py` (LOGBOOK below; `LOGBOOK <command> --help`).

### Layout

- `$folder_logbook/<year>/<month>/<YYYY-MM-DD>.md`: one note per day. ISO names, so they sort by date.
- `$name_base.base`: Obsidian Bases views of the days (all, and the ones not closed).

### A day note

Properties:

| Field | Meaning |
|---|---|
| `$field_date` | The day. |
| `$field_summary` | Short summary of the day, written when it is closed. |
| `$field_content` | List of what the day contains: topics, tasks touched, small tasks. |
| `$field_tasks`, `$field_projects` | Links to the tasks worked on that day and to their projects. `LOGBOOK add/log --task` fills them, and `--project` adds a project without a task. |
| `$field_contacts` | Links to the people the day's work was with (a meeting, a call), from `LOGBOOK add/log/micro --contact`. |
| `$field_closed` | `true` once the day is closed. |

Sections:

1. `# $heading_day_tasks`: checklist of what to do today, by priority, with links to tasks and notes. Items carried over from the previous day point to it (`↪ …` and a link to that day).
2. `# $heading_microtasks`: one `## <title>` per small task that came up during the day, with `### $heading_definition` and `### $heading_execution`. A small task that grows becomes a task with `LOGBOOK promote`.
3. `# $heading_journal`: timed entries (`- 14:32 — …`) about how the day goes, written by the user and by Copilot.
4. `# $heading_closing`: what was left pending when the day was closed, each item with its status and why (`- [ ] item — reason`). The next day starts from this list.

Use LOGBOOK to create days, add items and entries, promote small tasks and close the day. Write free text (definitions, executions, longer journal entries) directly.

Projects and contacts are terms of the vault's shared catalogs (`Catálogo/`, kept by docs or tasks): `--project` and `--contact` accept a name or an alias, and stop if the term doesn't exist. Ask the user before creating it with `python3 ~/.copilot/scripts-tools/internal/notes.py catalog add <catalog> "<name>" --description "..."`. Days and times are the vault's (the `timezone` option).

### Links

In the body of the notes, write standard Markdown links with the path relative to the current note, spaces as `%20`: `[text](../Folder/Note%20name.md)`, `[text](#Heading%20name)`, `[text](folder/file.png)`. Never `[[...]]` in the body: every system follows the same rule. Properties are the only exception and always use `[[Note name]]`, because it is the only form Obsidian treats as a link there. The scripts follow the same rule.
