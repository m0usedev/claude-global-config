# tasks 1.4.0: shared catalogs, a description per task, dates with time and edits by hand

## What changes

Contacts and projects become two of the shared catalogs of the vault (`Catálogo/Contactos/` and `Catálogo/Proyectos/` in Spanish, `Catalog/Contacts/` and `Catalog/Projects/` in English), one note per term and an index per catalog. They are the same catalogs the docs system uses, so a task, a docs note and a logbook day link to the same project or person.

`tasks.py` reads and creates contacts and projects through the catalogs, and accepts any term of them (docs and `notes.py catalog add` create terms too). A name is found without case or accents, and an alias of a term gives that term, also in the `list --project` and `--contact` filters. `contacts` and `projects` show each term's description and aliases, and `new-contact` and `new-project` take `--alias`. The terms don't carry `fileClass` any more: their `catalog` field says what they are.

A project no longer keeps the path of its code (`local_path`, `ruta` in Spanish). A path only holds on one machine, and the vault is shared through git with every machine. The current project is now recognised by its repository (the `origin` of the folder, or the repo linked with `manage_workspace_copilot`) or, without one, by the folder name among the term's name and aliases. The paths stay where they belong, in each machine's workspace. `new-project` takes `--from <folder>` instead of `--local-path`: it saves the folder's repository and, when the folder has another name, that name as an alias.

Every task has a `description` (`descripcion`): one line on what it is about, required by `new`, shown by `list`, `find`, `show` and the session context. The created and end dates carry the time (`YYYY-MM-DDTHH:MM:SS`); the due date stays a day. Two new dates, `modified` and `metadata_modified` (`modificada`, `metadatos_modificados`), say when the body and the properties last changed. Every date is written in the vault's time zone (the new `timezone` option, shared by every system of the vault).

Tasks edited by hand in Obsidian are reviewed, as docs notes are: each task's reviewed version is recorded in `.claude/note-hashes.txt` (shared through the vault's git). At the session start, when a turn ends (new hooks) and before any change, `tasks.py` compares the edited tasks with it and accepts what is valid on its own (dates from the edit, aliases turned into the term's name). It only reports a status changed without its history line, which `set-status --record --reason` writes after asking the user why, and values that aren't valid. `tasks.py check` lists what is left, `touch` takes a task as reviewed.

## Why

The user wants a single source of truth for values repeated across notes and systems. Before, the projects of tasks and the projects or technologies written in docs notes could drift apart.

## What it touches

`migrate.py` does it all, and `--dry-run` shows what it would do:

- `.claude/systems/tasks.json`: adds the `catalog` and `catalog_descriptions` labels, and the contacts and projects folders move into the catalogs folder.
- The contact and project notes move to their catalog folder. Every Markdown link to them in the vault is updated. The links in properties (`[[name]]`) don't change, because they go by name. A note whose name already exists in the catalog (for example, a project docs created first) is left in place and listed: merge the two notes by hand, keeping the fields of both, then delete the old one.
- An index per catalog and the index of the catalogs folder. Each contact and project gets the common term metadata (id, catalog, description, aliases and dates, from the file date) and loses its `fileClass`; its own fields stay.
- The local path of each project is removed. If its folder exists on this machine, its repository fills the term's when it has none, and its folder name becomes an alias when it differs from the term's name. A path that doesn't exist here is only reported: run the migration on the machine where the projects are, or add the repository afterwards with `notes.py catalog set <projects catalog> <name> <repository field>=owner/repo`. The `local_path` label leaves the config.
- `.claude/systems/tasks.json`: the labels `description`, `modified` and `metadata_modified`, and the `timezone` option (the one other systems of the vault already have, or this machine's).
- Every task: an empty `description`; `created` and `end_date` get the time of their history line (the first one, and the last one that reached the final status) when they were a day; `modified` and `metadata_modified` come from the last commit of the task, or its file date. The fields are put in the order of the template; unknown fields stay after them.
- The template is rewritten with the new fields, the Bases view gets a description column, and `.obsidian/types.json` the new types (dates with time).
- `.gitattributes`, if the vault has git: `* text=auto eol=lf` and `.claude/note-hashes.txt merge=union`.
- The tasks section of `.claude/CLAUDE.md` is rewritten from the template, to describe the catalogs, the new fields and the review of edits by hand.
- Every task as the migration leaves it is recorded as reviewed.

If the vault is going to be shared with docs (see docs 2.0.0, "share the vault with tasks and logbook"), apply this migration after that merge, so both systems end up with the same catalogs folder.

After the migration, `python3 ~/.copilot/scripts-tools/internal/notes.py catalog check` lists the terms without a description, and `tasks.py check` the tasks without one: offer to write them (one line from each task's summary), and set them with `tasks.py set <ref> description="..."` after the user's OK.
