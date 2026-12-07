# logbook 1.1.0: links in the vault's format

## What changes

Links in the body of the day notes follow the vault's link format, `useMarkdownLinks` in `<vault>/.obsidian/app.json`. With `true`, Copilot and `logbook.py` write Markdown links (`[2026-11-22](2026-11-22.md)`, `[Small task](#Small%20task)`). Otherwise they keep writing `[[wikilinks]]`. Properties (tasks, projects) always use `[[Note name]]`, because Obsidian only treats that form as a link there.

In `logbook.py`, this affects the mark of the items carried over from the previous day (`↪ pending from ...`), the checklist item of each small task, and the links to tasks in the checklist and the journal.

## Why

Vaults set to Markdown links ended up mixing both formats: Obsidian wrote Markdown links and the system wrote wikilinks.

## What it touches

`migrate.py` does it all:

- `.claude/CLAUDE.md`: in the logbook section, the description of the carried-over items no longer says `[[YYYY-MM-DD]]`, and the `### Links` subsection with the rule is added at the end.

Existing notes are not changed: their links keep working in both formats. `promote` recognizes the small task's checklist item in either format.
