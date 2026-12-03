# docs 1.1.0: link style option

## What changes

A new install option, `links` (`markdown` or `wikilinks`), sets how Copilot links notes. The default is `markdown`: standard links like `[text](relative/path.md)` instead of Obsidian's `[[wikilinks]]`.

## Why

Markdown links work outside Obsidian too (GitHub, VS Code, any Markdown viewer), so the notes stay portable.

## What it touches

`migrate.py` does it all:

- `.claude/systems/docs.json`: adds `"links": "markdown"` to `options` if it isn't there. Use `systems.py configure docs --option links=wikilinks` afterwards to keep wikilinks.
- `.claude/CLAUDE.md`: adds the line ``Link notes with `markdown` links.`` to the header of the docs section, before `Follow the docs:docs skill...`.

Existing notes are not changed: their `[[wikilinks]]` stay as they are. If the vault's index (`### Index`, Conventions) still says to use wikilinks, refresh that line with the docs:index skill.
