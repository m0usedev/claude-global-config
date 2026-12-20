---
name: docs
description: Find, read, create and update the user's documentation in their documentation vaults (Obsidian notes registered with the docs system), where notes are atomic, carry fixed metadata and live in groups with an index each. Use when the user asks to look something up in their docs or notes, to document something, to add, fix, split or extend a note, or when the current task needs context that may already be documented there.
---

# Documentation vaults

The session context lists the documentation vaults of this machine. Each vault describes its layout in `<vault>/.claude/CLAUDE.md` (docs section): read it once. For the language and options of a vault:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py status docs --json
```

Commands below: `DOCS` is `python3 ~/.copilot/systems/docs/scripts/docs.py` and `NOTES` is `python3 ~/.copilot/scripts-tools/internal/notes.py`. Add `--path <vault>` to DOCS when there are several vaults. Talk to the user in their language; write notes in the vault's language.

## How the vault is organized

- The notes live in the docs folder (`Docs/` or its translation). Each folder is a **group** of notes with a strong common link (a technology, a project, a domain), and can hold subgroups.
- Every group has an **index**, `index_docs_g_<n>.md`. Its metadata describe the group (`description`, `path`, parent, `content`, `subgroups`). Its body has an introduction written by hand and a generated block with a table of its subgroups, notes and other files, each with its description. The root index is `index_docs_g_0000.md`.
- The **catalogs** (`Catálogo/` or its translation) are the single source of truth for values repeated across notes and systems: one folder per catalog (Projects, Technologies, and any other that becomes useful, such as Clients), one note per term. Note fields linked to a catalog (`catalog_fields` in the config) hold `[[term]]` links.
- Every note has this metadata, written and maintained by DOCS: `id`, `group_id`, `group`, `description`, `type`, the catalog fields, `aliases`, `sources` (code paths, repos or URLs the note describes), `created`, `modified` (last change of the body), `metadata_modified` (last change of the metadata only). Field names are in the vault's language.

## Find and read

Reading never needs approval. Read by levels and stop as soon as you have what you need:

1. **Index metadata**: does this group cover what you're looking for? Start at the root index: `NOTES meta <docs>/index_docs_g_0000.md --fields description,subgroups`.
2. **Index body**: if the group fits, read the body of its index (from its `body_line`) and pick the candidate from the table.
   - If the candidate is a subgroup, go down to its index and repeat from step 1. The row in the parent usually confirms it already, so go straight to its body.
3. **Note metadata**: confirm the candidate with `NOTES meta <note> --fields description,type,...`. Ask only for the fields you need; read all the metadata only if they don't settle it.
4. **Note body**: if it's confirmed, or likely the right one, read the body with Read starting at its `body_line`.

If an index rules the topic out or doesn't settle it, read the metadata of that group's files (`NOTES meta <group folder> --fields description,type`) before opening any note. `DOCS find <text>` searches the metadata of every note (description, aliases, group, type, catalog fields) when you don't know the group. To see everything about a project, technology or contact, across groups and systems: `NOTES meta <vault> --recursive --term <term> --fields description,type` (it matches the term or any of its aliases in any property). Use Grep on the bodies only as a last resort.

When you answer from a note, cite its path. If a note contradicts the code or the current state of things, say so and offer to update it.

## Create or update notes

Every edit in a documentation vault asks the user for permission. Before an edit, say in one or two lines which note changes, what changes and why, so the user knows what they approve. Work one note at a time unless the user approved a batch.

### Atomic notes

A note holds only what directly serves its purpose. It can have several sections, and they stay in it as long as they are tied to that purpose. To decide whether a section becomes a note of its own, answer two questions:

- **Q1**: is there already another note (existing, or the one being written now) that would use this content exactly as it is?
- **Q2**: does the content have value on its own, outside this note (with at most a minimal, unavoidable context)?

| Q1 | Q2 | Result |
|---|---|---|
| yes | no | Extract it as a reusable piece: a note with the minimal context to understand it, linked from both notes. |
| yes | yes | Extract it as an independent note, linked from both notes. |
| no | no | It stays in the note. |
| no | yes | Not an extraction case: it describes a standalone note, which is what every new note is. |

- Extract only when Q1 is yes **now**. Never extract because the content might be useful some day: a section can be extracted later, when that note appears.
- When a new note needs a section of an existing note, propose the extraction at that moment.
- An extracted note goes to the group of its own concept, not to the group of the note it came from (a SQL error goes to the SQL group, not to the clients group). If no group fits, propose a new one.
- The proposal says: the name of the new note, its group (existing or new), and the links that change in each note.

### Names and groups

- Names describe the content, so moving through groups and recognising notes by name is intuitive.
- A group gathers notes with a strong common link, even if they don't link to each other. Create one only when there are notes for it: `DOCS group-new --name <name> --parent <group> --description "<what it holds>"`.
- To reorganise groups, never with `mv` or by hand (all of them keep the ids, fix every link and regenerate the indexes; run them first with `--dry-run` and show the user the result):
  - Move or rename a group with everything inside: `DOCS group-move <group> [--to <parent>] [--name <new name>]`.
  - Two groups that turn out to be the same thing: `DOCS group-merge <group> --into <other>` moves its notes, files and subgroups and removes it. It stops if a name exists in both.
  - Remove a group left empty: `DOCS group-remove <group>`. It lists the notes that linked to its index.
- Before creating a note, check that none already covers the topic (index, then `DOCS find`). Extending a note is better than a duplicate. Propose the title and the group first.

### Writing a note

1. Create it with DOCS, never by hand: it assigns the id, the group and the dates and updates the index.

   ```bash
   DOCS new --title "<title>" --group <group> --description "<one-line summary>" --type <type> \
     [--field <catalog field>=<term>,<term>] [--source <path or repo>] [--alias <synonym>] [--body-file <file>]
   ```

   The description is what the index shows, so make it specific: what the note says, not just its topic. `type` is one of the vault's `note_types`. Catalog values must exist: list them with `NOTES catalog list <catalog>` (it shows their aliases). A value that is an alias of a term (`JS` for `JavaScript`) is written as that term. Add a missing one with `--create-missing` only after telling the user, and give it a description with `NOTES catalog set <catalog> <term> description="..."`.
2. Write the body with Read and Edit (or pass it with `--body-file`, without the title).
3. Change metadata with `DOCS set <note> <field>=<value>...` (lists comma separated; an empty value removes an extra field). If the body changed what the note is about, update its `description` too.
4. After editing a note's body with Edit or Write, run `DOCS touch <note>`: it sets `modified` or `metadata_modified` by comparing with the last version the scripts wrote, and refreshes the indexes. A hook touches the notes you forget when the turn ends, but run it yourself so it goes into the commit.
5. To move or rename a note: `DOCS move <note> --to <group> [--name <new name>]`. It fixes every link to it and both indexes. Never move notes with `mv`.

Before editing a note, read it whole if the change touches its content or the metadata that summarises it (`description`, `type`, `sources`, catalog fields). Dates and group fields are changed by DOCS without reading the note.

### Rules for the content

- **Language**: the vault's language, whatever the language of the conversation.
- **Links**: standard Markdown links, the same rule as in every system. The path is relative to the current note, with the `.md` extension, and spaces and parentheses are encoded (`%20`, `%28`, `%29`): `[Deadlock](../SQL/Deadlock%20al%20actualizar.md)`, accents stay as they are. For a heading: `[Uso](java-test.md#Uso)`. Embeds too: `![diagram](diagram.png)`. Never write `[[...]]` in the body. Properties are the only exception: Obsidian only treats `[[Note]]` as a link there. If a note still has `[[wikilinks]]` in its body, don't rewrite them unless the user asks.
- **Attachments**: next to the note that uses them, unless `attachmentFolderPath` in `.obsidian/app.json` says otherwise. Describe each one in the "other files" table of the group index (the description column survives the regeneration).
- Don't change `.obsidian/`: that is the user's Obsidian configuration.

### Indexes and catalogs

- DOCS regenerates the generated block of an index on every change. Write the introduction of a group (above the generated block) by hand when the group is created or its scope changes, and keep the group `description` up to date with `DOCS set <index> description=...`.
- Catalog terms are notes too, with fixed metadata: id (`catalog_n_0001`), catalog, description, aliases and the three dates, plus the fields of the system that uses them (a project's repository, a contact's role). Terms keep no paths of one machine: the project Copilot works in is matched by its repository or folder name (`NOTES catalog current`). Create and change them with NOTES, never by hand: `NOTES catalog add <Catalog> <term> --description "..." [--alias <other spelling>]...` and `NOTES catalog set <Catalog> <term> description="..." aliases=a,b`. A term's body is free text, edited like a note (and touched with `DOCS touch <term>`).
- Aliases: when the same thing is written in several ways (JS / javascript), keep one term and the other spellings as its aliases. `DOCS check` reports a note value that is an alias, with the term to use instead.
- New catalog: `NOTES catalog new-type <Catalog> --description "..."`, then link a note field to it with `python3 ~/.copilot/scripts-tools/internal/systems.py configure docs --option catalog_fields=<field>:<Catalog>,...` (list every pair, the old ones included). Renaming a term (`NOTES catalog rename <Catalog> <old> <new>`) fixes the links in every note of the vault, updates their metadata date and keeps the old name as an alias. Notes edited by hand and not reviewed yet keep waiting for their review.

## Check and save

- `DOCS check` lists what is wrong or was changed outside the scripts: missing metadata, notes in the wrong group, values that aren't in the catalogs, stale indexes, and notes edited by hand (in Obsidian) since their reviewed version. It prints nothing when all is right. The session context says when there is something to review.
  - For notes edited by hand, follow "Review notes edited outside Copilot" below.
  - The reviewed version of each note is recorded in the vault (`.claude/note-hashes.txt`, one hash per note) and travels with its git: what was reviewed on another machine doesn't show up again after a pull, and a file whose date changed without a content change (a sync tool) isn't reported. `DOCS check --accept` takes every file as reviewed as it is; use it only when the user says so.
  - DOCS refuses to change (`set`, `move`, `group-move`, `group-merge`, and `catalog set` / `rename`) a note edited by hand and not reviewed yet, because that edit would go unseen. Review it first (below), then retry.
  - Dates and times are written in the vault's time zone (the `timezone` option), whatever the machine's is.
  - If `check` reports an id repeated in two notes (two machines created notes at the same time), tell the user: fix it by hand in one of them with a free id, then `DOCS touch` it.
- If the vault's `history` option is `claude-commits`, save each change in its local git history, after `DOCS touch`:

  ```bash
  python3 ~/.copilot/scripts-tools/internal/systems.py snapshot docs --path <vault> -m "<what changed, in the vault's language>"
  ```

  It commits locally and never pushes. With `obsidian-git` or `manual`, don't commit.

## Review notes edited outside Copilot

When `DOCS check` (or the session context) reports notes changed outside the scripts, the user (or another tool) edited them. Review them before anything else in the vault:

1. `DOCS changes` shows, for each one, only what changed since its reviewed version (taken from git, or from this machine's copy). Don't read the whole note to find the change; read more of it only if the diff isn't enough to understand it.
2. Decide what the change requires:
   - **Metadata**: are `description`, `type`, the catalog fields, `aliases` and `sources` still right for the new content? A new topic, technology or project in the text usually means a new catalog value.
   - **Atomization**: apply the rule of "Atomic notes" to what was added. A new section that another note already has, or that another existing note would use as it is (Q1 yes), is a candidate for extraction. Content about a different subject belongs in its own note, in the group of that subject.
   - **Links and consistency**: links to notes that don't exist, or statements that now contradict other notes.
   - **Group**: if the note now fits another group better, propose moving it.
3. Tell the user what you found and propose the changes. Apply them after their approval.
4. `DOCS touch <note>` once the note is reviewed, with or without changes. Its `modified` keeps the date of the user's edit (the commit's date if it came with a pull, otherwise the file's), not the date of the review. Then save the snapshot.

## While working on other tasks

- If the task touches something the index says is documented (a procedure, an architecture, a setup), read that note instead of guessing.
- If the task changes something a note describes (its `sources` say which code), propose updating the note when the task is done. Don't update it silently.
