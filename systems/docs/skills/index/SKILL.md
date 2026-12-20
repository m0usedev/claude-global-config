---
name: index
description: Build, refresh or review the indexes and catalogs of a documentation vault - the index_docs_g_<n>.md of each group (folder) of notes, their descriptions and introductions, and the shared catalogs (projects, technologies...). Use right after the docs system is installed or migrated on a vault, when DOCS check reports stale indexes, missing descriptions or notes changed by hand, after the user reorganised folders in Obsidian, or when the user asks to review the organisation of their docs.
---

# Indexes and catalogs of a documentation vault

Each group (folder) of the docs folder has an index, `index_docs_g_<n>.md`. It is how Copilot finds things without opening every note, so it must be accurate. The script generates the mechanical part; you write what needs judgment.

`DOCS` is `python3 ~/.copilot/systems/docs/scripts/docs.py` and `NOTES` is `python3 ~/.copilot/scripts-tools/internal/notes.py`. Add `--path <vault>` to DOCS when there are several vaults.

| Part of an index | Who writes it |
|---|---|
| Metadata: `id`, `group`, `path`, parent, `content`, `subgroups`, dates | DOCS |
| Generated block (`<!-- docs:index:start -->` … `end`): tables of subgroups, notes and other files with their descriptions | DOCS, from the `description` of each note and subgroup index |
| `description` of the group | You: `DOCS set <index> description="..."` |
| Introduction (between the title and the generated block): what the group holds and how it is organised | You, with Edit |
| Description of a non-Markdown file (image, PDF...) | You, in its row of the "other files" table: DOCS keeps it |

## 1. Locate the vault

Take the path from the session context or from `python3 ~/.copilot/scripts-tools/internal/systems.py status docs --json`. If there are several vaults and the user didn't say which, ask. Read the docs section of `<vault>/.claude/CLAUDE.md`.

## 2. See what needs work

```bash
DOCS check
```

It lists folders without an index, indexes and notes without a description, stale indexes, catalog terms without a description, and files changed outside the scripts.

## 3. Fix it

1. `DOCS index --all` creates the missing indexes and regenerates every generated block. It never touches the introductions.
2. For each group without a `description`: look at its notes (`NOTES meta <folder> --fields description`) and write one line that says what the group holds. Show the user the proposed descriptions, then set them with `DOCS set`.
3. For each note without a `description` or `type`: read its metadata, and its body only if needed, and propose them. Group the proposals per folder so the user approves them in one go.
4. Write or update the introduction of a group when it is new or its scope changed. Keep it short: two to five lines.
5. Notes edited by hand: review them as the docs:docs skill says ("Review notes edited outside Copilot"): `DOCS changes` shows only what changed; check metadata, atomization, links and group; propose; then `DOCS touch <note>`.
6. Catalogs: `NOTES catalog check` lists catalogs and terms without a description, terms without an id (created by hand: `NOTES catalog refresh` gives them id and dates) and aliases used by two terms. Propose the descriptions and set them with `NOTES catalog set <Catalog> <term> description="..."`.

Every edit in the vault needs the user's approval: show what you will write before writing it.

## 4. Review the organisation (when the user asks)

- Groups with a single note, or with notes that don't share a strong link: propose moving the notes (`DOCS move`), merging the group into another (`DOCS group-merge`) or moving it under a better parent (`DOCS group-move`). Run them with `--dry-run` first.
- Notes that mix topics, or sections repeated across notes: apply the atomization rule of the docs:docs skill.
- Names that don't describe the content: propose a better one (`DOCS move <note> --to <same group> --name <new>`, or `DOCS group-move <group> --name <new>` for a group).
- Values written in different ways for the same thing (Java / java / JDK): keep one term and make the others its aliases (`NOTES catalog set <Catalog> <term> aliases=...`, or `NOTES catalog rename`, which keeps the old name as an alias).

## 5. Save

If the vault's `history` option is `claude-commits`:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py snapshot docs --path <vault> -m "<what changed, in the vault's language>"
```
