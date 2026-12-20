## Tasks: $description

This folder is an instance of the `tasks` system of claude-global-config (`~/.copilot/systems/tasks`).
Notes are written in `$language`, field names and section titles included. Instance config (options, workflow,
labels): `.claude/systems/tasks.json`. Work here through the skills tasks:new, tasks:open and tasks:tasks, and
the script `python3 ~/.copilot/systems/tasks/scripts/tasks.py` (TASKS below; `TASKS <command> --help`).

### Layout

- `$folder_tasks/<id> <title>/<id> <title>.md`: one folder per task with its note. Next to it, `<id> $name_remote_note.md` holds the copy of the remote task (its description and comments) when the task has a URL, and `$folder_resources/` holds its files.
- `$folder_contacts/<name>.md` and `$folder_projects/<name>.md`: one note per contact and per project. They are two of the shared catalogs of the vault (`$catalog_folder/`), each with its index, so docs and logbook notes link to the same terms. Tasks link to them. A project note can have `$field_repository` (`owner/repo`) but no path: paths differ on each machine. The project Copilot works in is recognised by its repository or by its folder name among the term's name and aliases (`notes.py catalog current`). Each term has an id, a description, aliases (other ways to write the name, which resolve to the term) and dates. Create them with `TASKS new-contact` and `TASKS new-project` (with `--description` and `--alias`); other catalogs, and descriptions or aliases of existing terms, are managed with `python3 ~/.copilot/scripts-tools/internal/notes.py catalog`.
- `$name_states_note.md`: the status workflow as a diagram. `TASKS render` regenerates it; don't edit it by hand.
- `$name_tasks_base.base`: Obsidian Bases views of the tasks. `$folder_templates/$name_task_template.md`: template to create a task by hand in Obsidian.

### Fields of a task

| Field | Rule |
|---|---|
| `$field_id` | Unique: the external id (from the task's URL) or a local one (`$option_id_prefix-0001`). |
| `$field_description` | One line on what the task is about. Required: lists, searches and the session context show it. |
| `$field_status`, `$field_status_reason` | Change them only with `TASKS set-status`: it checks the workflow, requires a new reason and logs the change in the history. |
| `$field_personal_status` | The user's own status, separate from the workflow (`TASKS set-personal-status`). |
| `$field_priority`, `$field_task_type`, `$field_difficulty` | One of the values of the instance options. |
| `$field_due_date` | `YYYY-MM-DD`. |
| `$field_created`, `$field_end_date` | `YYYY-MM-DDTHH:MM:SS`. The end date is set when the task reaches a final status. |
| `$field_modified`, `$field_metadata_modified` | `YYYY-MM-DDTHH:MM:SS`: the last change of the body and of the properties. TASKS keeps them, also for edits made by hand. |
| `$field_projects`, `$field_contacts` | Links to project and contact notes. At least one contact. |
| `$field_url` | The task in its original tool, if it has one. |
| `$field_parent`, `$field_depends_on`, `$field_related` | A parent task (subtasks are found through it), tasks that must be done before, and related tasks without order. |

Change fields with `TASKS set`, so values and links are validated. The title is the file name; the original title goes in `aliases` when it has characters a file name can't have. Dates and times are in the vault's time zone (the `timezone` option), the same on every machine.

The user may edit tasks by hand in Obsidian. Each task's reviewed version is recorded in `.claude/note-hashes.txt` (it travels with the vault's git). At the session start, when a turn ends and before any TASKS change, edited tasks are compared with it: valid edits are accepted on their own (dates from the edit, aliases turned into the term's name); a status changed without its history line is recorded with `TASKS set-status <ref> --record --reason "<why>"` after asking the user, and invalid values are fixed with the user. `TASKS check` lists what is left.

### Sections of a task note

1. `# $heading_summary`: what the task is about, in the user's words.
2. `# $heading_checklist`: checklist of the steps, in order, with subtasks indented.
3. `# $heading_analysis`: how to do it, one `##` per area.
4. `# $heading_technical_summary`: per area, `### $heading_done` (what changed: files, branch, commits, PR) and `### $heading_pending` (what is left and the context needed to do it). Pending items are removed as they get done; at the end only the summary of what was done remains.
5. `# $heading_apply`: checklist to deploy or apply the task.
6. `# $heading_history`: one line per status change, written by `TASKS set-status`.

Write the content of these sections directly. Use TASKS for the structure: creating tasks, statuses, fields and relations.

### Links

In the body of the notes, write standard Markdown links with the path relative to the current note, spaces as `%20`: `[text](../Folder/Note%20name.md)`, `[text](#Heading%20name)`, `[text](folder/file.png)`. Never `[[...]]` in the body: every system follows the same rule. Properties are the only exception and always use `[[Note name]]`, because it is the only form Obsidian treats as a link there. The scripts follow the same rule.
