# logbook 1.3.0: projects and contacts without a task, and the vault's time zone

## What changes

`logbook.py add`, `log` and `micro` take `--project` and `--contact` (repeatable): they link work that has no task (a meeting, a call, a review) to a project or a person of the vault's shared catalogs. The terms go in the day's properties (`projects`, and the new `contacts` field, `contactos` in Spanish) and, as Markdown links, at the end of the line. A name can be an alias of the term. A term that isn't in the catalog stops the command, so Copilot asks the user before creating it with `notes.py catalog add`.

The days and the journal times follow the vault's time zone (the new `timezone` option, shared by every system of the vault), not the machine's.

`promote` requires `--description`, because tasks 1.4.0 requires a description for every task.

## Why

The logbook only reached projects through tasks: a meeting with a person or about a project, without a task, left no trace that the project or the contact notes could find. And a machine in another time zone (a WSL or a server in UTC) wrote the wrong day or time.

## What it touches

`migrate.py` does it all, and `--dry-run` shows what it would do:

- `.claude/systems/logbook.json`: the `contacts` field label after the projects one, and the `timezone` option (the one other systems of the vault already have, or this machine's).
- `.obsidian/types.json`: the contacts property as a list.
- `.gitattributes`, if the vault has git: `* text=auto eol=lf` and `.claude/note-hashes.txt merge=union`.
- The logbook section of `.claude/CLAUDE.md` is rewritten from the template. Text outside the section is kept.

Existing days don't change: the contacts property is added the first time it is used. `--project` and `--contact` need docs or tasks in the same vault, since they keep the catalogs.
