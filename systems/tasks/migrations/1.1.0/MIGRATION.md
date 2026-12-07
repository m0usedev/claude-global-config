# tasks 1.1.0: links in the vault's format

## What changes

Links in the body of the notes follow the vault's link format, `useMarkdownLinks` in `<vault>/.obsidian/app.json`. With `true`, Copilot and `tasks.py` write Markdown links (`[text](Note%20name.md)`). Otherwise they keep writing `[[wikilinks]]`. Properties (projects, contacts, parent, dependencies, related) always use `[[Note name]]`, because Obsidian only treats that form as a link there.

In `tasks.py`, this affects the link to the remote note at the top of a new task (`> [!info] ...`).

## Why

Vaults set to Markdown links ended up mixing both formats: Obsidian wrote Markdown links and the system wrote wikilinks.

## What it touches

`migrate.py` does it all:

- `.claude/CLAUDE.md`: adds the `### Links` subsection with the rule at the end of the tasks section.

Existing notes are not changed: their links keep working in both formats.
