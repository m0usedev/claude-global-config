# logbook 1.2.0: standard Markdown links in every system

## What changes

The body of the notes always uses standard Markdown links, with the path relative to the current note and spaces as `%20`: `[text](../Folder/Note%20name.md)`, `[text](#Heading%20name)`. Copilot and the scripts never write `[[wikilinks]]` there any more. The mark of a carried-over item points to the previous day with its relative path (`↪ pending from [2026-11-30](../11/2026-11-30.md)`). Properties (frontmatter) are the only exception: they keep `[[Note name]]`, because it is the only form Obsidian treats as a link there. Links between different vaults stay as `obsidian://` links, because Obsidian doesn't open paths outside the vault.

## Why

The user wants one link style everywhere: standard Markdown links work in Obsidian, GitHub, VS Code and any Markdown viewer. Before, each system decided it differently (the vault's `useMarkdownLinks` setting in tasks and logbook).

## What it touches

`migrate.py` does it all, and `--dry-run` shows what it would do:

- `.claude/CLAUDE.md`: the `### Links` subsection of the logbook section asks for standard Markdown links.
- `.obsidian/app.json` of the vault: `useMarkdownLinks: true` and `newLinkFormat: relative`, so Obsidian creates links the same way. The other settings stay.
- The day notes of the logbook folder: the wikilinks in the body become Markdown links with the relative path (`[[note]]`, `[[note#Heading|text]]`, `[[#Heading]]`, embeds like `![[image.png]]`). Properties and code are not touched. A wikilink to a note that doesn't exist, or whose name is repeated in the vault, stays as it is, and the migration lists it so the user can fix it by hand.
