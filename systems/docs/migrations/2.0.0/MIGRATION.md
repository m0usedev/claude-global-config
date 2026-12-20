# docs 2.0.0: atomic notes, fixed metadata, a group index per folder and shared catalogs

## What changes

- **Layout**: the notes move into the docs folder (`Docs/` in English and Spanish), next to the catalogs folder (`Catalog/` / `Catálogo/`). The vault root stays free for other systems (tasks, logbook), so the three can share one vault.
- **Groups and indexes**: every folder of the docs folder is a group with an index, `index_docs_g_<n>.md` (`index_docs_g_0000.md` is the root). The index metadata describe the group (`id`, `group`, `path`, `description`, parent, `content`, `subgroups`, dates) and its body lists the subgroups, notes and other files with their descriptions. `docs.py` generates that list; the introduction and the description of the group are written by Copilot.
- **Note metadata**: `id` (`docs_n_0001`), `group_id`, `group`, `description`, `type`, the catalog fields (`projects`, `technologies`, extensible), `aliases`, `sources`, `created`, `modified`, `metadata_modified`. `tags` are no longer used.
- **Catalogs**: shared, extensible lists of values (projects, technologies, and later clients, colleagues...), one folder per catalog and one note per term, each with its index (`index_catalog_g_<n>.md`). A term has an id (`catalog_n_0001`), its catalog, a description, aliases (other spellings that resolve to it) and the three dates. Note fields point to them with `[[term]]`.
- **Script and hooks**: `scripts/docs.py` creates notes and groups, keeps dates and indexes, moves or renames notes and whole groups (and merges groups) fixing links, searches the metadata and checks consistency. Notes edited by hand are detected and `docs.py changes` shows only what changed in them. The reviewed version of each note is recorded in the vault (`.claude/note-hashes.txt`, the git hash of each file), so it travels with the vault's git: what one machine reviewed isn't reported again on another after a pull, and a file whose date changed without a content change (a sync tool) isn't reported. The diff comes from git, or from a local copy (`~/.cache/claude-systems/`) for files not committed yet. `docs.py` refuses to change a note edited by hand until it is reviewed (`docs.py touch`), so no edit goes unseen. A hook records the notes Copilot edits and touches their dates at the end of the turn. `scripts-tools/internal/notes.py` reads metadata by levels (`meta`) and manages catalogs (`catalog`).
- **Options**: `structure` is removed (groups are created when they are needed). New: `note_types`, `catalog_fields` and `timezone`: the time zone of every date written in the notes (`Europe/Madrid`), the same for every system of the vault and on every machine, whatever the machine's zone (a WSL or a server in UTC). Dates are written without offset, as Obsidian expects.
- **Sharing the vault**: `.gitattributes` gets `* text=auto eol=lf` (the same line endings on Linux, WSL and Windows) and `.claude/note-hashes.txt merge=union` (two machines that reviewed notes at the same time merge their lines without conflict). On disks that don't tell upper from lower case (Windows, `/mnt/c` from WSL), renaming a note or group that only changes its case works.
- **Permissions**: edits ask only in the docs and catalogs folders (`edit_paths`), so the vault root can be shared with systems that edit without asking.
- **The docs section of `.claude/CLAUDE.md`**: it no longer holds the index; it describes the layout and the reading rule. The old index stays in the git history.

## Why

The user wants atomic notes, metadata that let Copilot decide what to read without opening every note (index → metadata → body), and a single source of truth for values repeated across notes and systems. The vault can be shared with tasks and logbook so their notes link to the same catalogs.

## What it touches

`migrate.py` does the mechanical part (`--dry-run` shows it first):

- `.claude/systems/docs.json`: new `labels`, `note_types`, `catalog_fields` and `timezone` (the one other systems of the vault already have, or this machine's); `structure` removed.
- `.gitattributes`, if the vault has git: the two lines above.
- Every top-level folder and note of the vault (except hidden folders and the ones of other systems in the same folder) moves into the docs folder. Relative links between them keep working.
- Every note gets `id`, `group_id`, `group`, the catalog fields, `aliases`, `sources`, `created` and `modified` (from the git history, or the file date, both in the vault's time zone) and `metadata_modified`. Its old fields stay after the new ones; the migration lists them.
- An index in every folder, the catalogs of `catalog_fields` with their indexes, and the property types in `.obsidian/types.json`.
- The docs section of `.claude/CLAUDE.md` is rewritten from the template. Text outside the section is kept.

## Steps

Do them in order. Every edit in the vault needs the user's approval, as always in docs.

1. **Run the migration**: `systems.py migrate docs --path <vault> --dry-run`, explain the output, then without `--dry-run`. Save with `systems.py snapshot docs --path <vault> -m "<migration docs 2.0.0>"`.
2. **Old fields**: for each old field the migration listed, agree with the user what to do. Typical mapping:
   - a language or framework (`lenguaje`, `language`) → a term of the technologies catalog: `docs.py set <note> tecnologias=Java --create-missing`;
   - a path or repo (`ruta`, `path`, `repo`) → `sources`: `docs.py set <note> fuentes=~/proyects/java-test`;
   - a last-update date (`actualizado`, `updated`) → remove it, `modified` replaces it: `docs.py set <note> actualizado=`;
   - `tags` → remove them, or map each tag to a catalog or to `type`;
   - anything else (`estado`, `jdk`...) → keep it as an extra field or remove it, as the user prefers.
3. **Descriptions and types**: follow the docs:index skill. `docs.py check` lists the notes and groups without `description`. Propose them per folder (and the `type` of each note), then write them with `docs.py set`. Write a short introduction for each group index.
4. **Names that clash with catalog terms**: a note and a catalog term with the same name make `[[name]]` ambiguous in Obsidian. For example, the project note `java-test.md` and the term `Proyectos/java-test.md`. Rename the note with a descriptive name: `docs.py move <note> --to <its group> --name "<descriptive name>"`.
5. **Save**: `systems.py snapshot docs --path <vault> -m "<descriptions and metadata>"`.

### Optional: share the vault with tasks and logbook

Do it when the user wants one vault for the three systems, so their notes link to the same catalogs. It needs docs 2.0.0 applied (above) and is done once: the other machines get the result through the vault sync (see the last section). `S` is the docs vault and `T` the vault of tasks and logbook. Both must have the same `history` option and no uncommitted changes (`git -C <path> status --short`).

Each git command that changes a repo follows the git-usage-rules skill: explain it, then run it so the user approves it.

1. Ask the user to close Obsidian, and make a backup of both folders (`cp -a "<S>" "<S>.backup"`, the same for T).
2. `T` must not have a `Docs/` or `Catálogo/` folder (or their translations) yet. If it has, stop and ask.
3. In `S`, remove what T already has: `git -C "<S>" rm -r -q --ignore-unmatch .obsidian .gitignore .claude/CLAUDE.md`, then commit it (`git -C "<S>" commit -m "<prepare the merge into the shared vault>"`). Only the docs folder, the catalogs and `.claude/systems/docs.json` are left.
4. In `T`, bring the history of S: `git -C "<T>" fetch "<S>" HEAD`, then `git -C "<T>" merge --allow-unrelated-histories --no-edit FETCH_HEAD`. Check that the history of the notes was kept: `git -C "<T>" log --follow --oneline -- "<a note in Docs/>"`.
5. Register docs in T:
   1. `systems.py uninstall docs --path "<S>"`;
   2. `systems.py install docs --path "<T>" --adopt --description "<description of the vault>"`. It keeps the config that came with the merge, adds the docs section to `T/.claude/CLAUDE.md`, the property types and the permissions (edits ask only in the docs and catalogs folders).
6. `docs.py check --accept --path "<T>"`, so the files of the new location are the baseline.
7. Links between the two old vaults were `obsidian://open?vault=<name of S>&file=...` links. Search for them in the notes of T (`grep -rl "obsidian://open?vault=<name of S>"`) and turn each one into a standard Markdown link with the path relative to the note. Do the same with the links from docs notes to the old vault of T.
8. Apply the migration of tasks to 1.4.0, which moves its projects and contacts into the shared catalogs.
9. Tell the user that the old folder S is no longer used. Deleting it, and the backups, is their decision.

### On the other machines

The instance data travels with the vault, so the migration is not repeated: `.claude/systems/docs.json` already says 2.0.0.

- If only step 1 above was done: sync the vault. The reviewed versions come with it, so nothing is reported unless someone edited notes by hand since.
- If the vaults were merged: sync the shared vault, then re-register docs there: `systems.py uninstall docs --path <old S>` and `systems.py install docs --path <T> --adopt`.
