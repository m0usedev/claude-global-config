---
name: index
description: Build or refresh the index of a documentation vault, the docs section of <vault>/.claude/CLAUDE.md that tells Copilot how the vault is organized, where each topic lives and which conventions its notes follow. Use right after the docs system is installed on a vault, when the index says it isn't built yet, or after the vault's structure changed.
---

# Index of a documentation vault

The index lets Copilot find things in the vault without exploring it every time. It is loaded as context, so keep it short and accurate.

## 1. Locate the vault

Take the path from the session context or from `python3 ~/.copilot/scripts-tools/internal/systems.py status docs --json`. If there are several vaults and the user didn't say which, ask.

## 2. Explore

- List the folders up to three levels deep and count the notes in each one. Skip `.obsidian/`, `.trash/`, `.git/` and `.claude/`.
- Read the titles in each main folder and open two or three notes per folder to learn what they cover.
- Note the conventions: file naming, frontmatter fields, tags, link style, templates folder, attachments folder (`.obsidian/app.json`), index notes or MOCs.
- In a large vault, sample: the goal is a map, not a summary of every note.

## 3. Write the index

Write it in English. Note and folder names stay as they are. Replace only the `### Index` part inside the docs section, between `<!-- system:docs:start -->` and `<!-- system:docs:end -->`, and keep the header lines above it. Never change anything outside that section: other systems and the user may have their own content in the same file.

Content, in this order and under about 80 lines:

1. **Purpose**: what this vault documents, in one or two lines.
2. **Structure**: the folder tree, two or three levels, with what each folder holds.
3. **Where to find**: a table mapping the main topics to their folders or notes.
4. **Conventions**: naming, frontmatter, tags, links, attachments, templates. For links, write the vault's `links` option (`markdown` or `wikilinks`), not what the existing notes happen to use; if they use the other style, say so.
5. **Entry points**: index notes or MOCs, if there are any.

Editing `.claude/CLAUDE.md` is an edit in the vault: show the user the proposed index first, then write it (the harness asks for permission).

## 4. Save

If the vault's `history` option is `claude-commits`:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py snapshot docs --path <vault> -m "<index updated, in the vault's language>"
```
