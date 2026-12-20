## Documentation vault: $description

This folder is an instance of the `$system` system of claude-global-config (`~/.copilot/systems/$system`).
Notes are written in `$language`, field names included. Instance config: `.claude/systems/$system.json`.
Work here through the skills docs:docs and docs:index, and the script
`python3 ~/.copilot/systems/docs/scripts/docs.py` (DOCS below; `DOCS <command> --help`).

### Layout

- `$folder_docs/`: the documentation. Each folder is a group of closely related notes and has its own index,
  `index_docs_g_<n>.md`. The root index is `$folder_docs/index_docs_g_0000.md`: start every search there.
- `$folder_catalog/`: the shared catalogs (projects, technologies...), one folder per catalog and one note per term,
  each catalog with its index. The catalog fields of the notes link to these terms.

### Reading

By levels, loading as little as possible: index metadata → index body (pick the note or subgroup) → note metadata
(`python3 ~/.copilot/scripts-tools/internal/notes.py meta <note> --fields ...`) → note body from its `body_line`.
If an index doesn't settle it, read the metadata of the files of that group before opening any note.

### Notes

- Atomic: a note holds only what serves its purpose. The docs:docs skill has the rule to extract a section.
- Descriptive names, so moving between groups is intuitive.
- Metadata: `$field_id`, `$field_group_id`, `$field_group`, `$field_description`, `$field_type`, the catalog fields,
  `$field_aliases`, `$field_sources`, `$field_created`, `$field_modified`, `$field_metadata_modified`. DOCS creates and
  maintains them: `DOCS new`, `DOCS set`, `DOCS touch`, `DOCS move`. Groups change with `DOCS group-move`,
  `group-merge` and `group-remove`, never by hand.
- Links: standard Markdown links with the path relative to the note, spaces as `%20`:
  `[text](../Folder/Note%20name.md)`. Never `[[...]]` in the body. Properties are the only exception: they use
  `[[Note name]]`, the only form Obsidian treats as a link there.
