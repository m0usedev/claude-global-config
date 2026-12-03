---
name: docs
description: Find, read, create and update the user's documentation in their documentation vaults (Obsidian notes registered with the docs system). Use when the user asks to look something up in their docs or notes, to document something, to add, fix or extend a note, or when the current task needs context that may already be documented there.
---

# Documentation vaults

The session context lists the documentation vaults of this machine. For their language and options run:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py status docs --json
```

Each vault has an index of its structure in `<vault>/.claude/CLAUDE.md`, inside the `docs` section. Talk to the user in their language.

## Find and read

Reading never needs approval.

1. Read the vault's index first. If it says it isn't built yet, search anyway and offer to build it with the docs:index skill.
2. Search with Grep and Glob inside the vault, starting where the index points. Read only the notes you need.
3. When you answer from a note, cite its path. If a note contradicts the code or the current state of things, say so and offer to update it.

## Create or update a note

Every edit in a documentation vault asks the user for permission. Before the edit, say in one or two lines which note changes, what changes and why, so the user knows what they approve. Work one note at a time unless the user approved a batch.

- **Language**: write the content in the vault's language (`language` in its config), whatever the language of the conversation.
- **Conventions**: look at two or three notes next to the one you write and follow them: folder, file naming, headings, frontmatter fields, tags. The index lists the vault's conventions.
- **Links**: the vault's `links` option sets the style, and it wins over what the notes or the index show (an instance without the option uses `markdown`).
  - `markdown`: standard Markdown links with the path relative to the current note and the `.md` extension: `[Java test](../Proyectos/java-test.md)`, `[Uso](java-test.md#uso)` for a heading. Wrap paths with spaces in angle brackets: `[Mi nota](<Área de pruebas/Mi nota.md>)`. Embeds (images, attachments) too: `![diagram](recursos/diagram.png)`. Never write `[[...]]`.
  - `wikilinks`: Obsidian links: `[[java-test]]`, `[[java-test#Uso|Uso]]`, `![[diagram.png]]`.
  - Don't rewrite the existing links of a note in the other style unless the user asks: only the links you add follow the option.
- **New notes**: first check that no note already covers the topic. Extending an existing note is better than a duplicate. Propose the title and the folder before creating it.
- **Attachments**: save them where the vault expects (`attachmentFolderPath` in `.obsidian/app.json`). If it isn't set, next to the note.
- Don't change `.obsidian/`: that is the user's Obsidian configuration.

After the change:

1. If the structure changed (a new folder, notes moved, a new main topic), update the index following the docs:index skill.
2. If the vault's `history` option is `claude-commits`, save the change in its local git history:

   ```bash
   python3 ~/.copilot/scripts-tools/internal/systems.py snapshot docs --path <vault> -m "<what changed, in the vault's language>"
   ```

   It commits locally and never pushes. With `obsidian-git` or `manual`, don't commit.

## While working on other tasks

- If the task touches something the index says is documented (a procedure, an architecture, a setup), read that note instead of guessing.
- If the task changes something a note describes, propose updating the note when the task is done. Don't update it silently.
