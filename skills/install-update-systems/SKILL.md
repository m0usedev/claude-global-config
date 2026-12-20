---
name: install-update-systems
description: "Install, update, repair or uninstall the optional systems of the Copilot configuration (~/.copilot/systems: documentation vaults, tasks and a daily logbook) on this machine. Asks the install options, creates or adopts the instance folder, applies pending migrations after the repo was updated, and removes systems without deleting any notes. Use when the user asks to install, set up, update, migrate, repair or remove a system, after install-update-copilot-config pulled changes in systems/, or when the session context reports pending updates for a system."
---

# Install and update the installable systems

All changes go through one tool. Call it by path:

```bash
python3 ~/.copilot/scripts-tools/internal/systems.py <subcommand>
```

It's written `SYSTEMS` below. Talk to the user in their language. Before any step that changes something, explain what it will do.

## How a system works

- **The logic** lives in `~/.copilot/systems/<id>`: a Copilot CLI plugin (skills, hooks) plus `system.json`, its manifest. It is versioned and loads in place from the repo, so a `git pull` updates it with no reinstall.
- **The instance** is the user's data folder (usually an Obsidian vault), outside `~/.copilot`. Its config, `<instance>/.claude/systems/<id>.json`, stores the language, the options chosen at install and the version of the data. Only the data needs migrations.
- **On this machine**:
  - `~/.copilot/systems.machine.json` records where each instance is.
  - The symlink `~/.copilot/systems-enabled/<id>` enables the plugin. Copilot CLI loads it with one `--plugin-dir` per plugin, which `copilot_setup` and the `copilot` alias pass. The VS Code extension doesn't load it.
- **Shared with Claude Code**: the `claude-code` branch (`~/.claude`) installs the same systems on the same instances. If an instance is already installed there, install it here with `--adopt` on the same path: its config, language, options and `.claude/CLAUDE.md` section are kept as they are. Migrations change the shared data, so after migrating here, the other branch must have the same system version.

## Install

1. `SYSTEMS list`: show the available systems in a short table and ask which one to install.
2. `SYSTEMS status <id> --json`: gives the options, defaults, install modes, permissions and requirements.
   - If `obsidian` is `recommended` and isn't installed, say so: the system works without it, but Obsidian is the intended way to read and edit the notes.
   - Explain the permissions in plain words. Example for `docs`: "Copilot reads the vault without asking; every edit asks you first."
3. Ask the user, with the default first:
   - **Where**:
     - A new folder (`--new`).
     - An existing folder (`--adopt`).
     - The folder or vault of another installed system, so their notes link to each other with standard Markdown links and relative paths (`--adopt` there). Recommend one folder for docs, tasks and logbook: the logbook links the tasks worked on each day, and the three share the catalogs (projects, technologies, contacts...). Each system keeps its own folders inside, and docs asks before editing only in its own (`edit_paths`). Systems in the same folder share its git, so they need the same `history` and `timezone` options: `install` refuses a different value, and `configure` changes them in every system of the folder. In separate vaults the links still work, as `obsidian://` links, but the catalogs aren't shared.

     The tool refuses folders inside `~/.copilot`.
   - **Description**: short and optional, for example "work" or "personal".
   - **Each option of the manifest**: use its `description` and show its values. Ask `language` first: the defaults of the other options come from it, under `language_defaults.<language>` in the status JSON.
     - `language` is the language of the notes Copilot writes (field names and section titles included), not of the conversation.
     - `history`:
       - `claude-commits`: Copilot commits each change locally and never pushes.
       - `obsidian-git`: the Obsidian Git plugin commits.
       - `manual`: the user handles it.
     - `list` options (priorities, task types, areas…): show the default list and let the user accept it or change it. Pass it comma separated: `--option priorities="low,medium,high"`. With `allow_empty`, an empty list means free text.
     - `workflow` options: show each preset with its statuses (`language_defaults.<language>.workflows`). For a custom one, agree the statuses, the initial and final ones and the allowed changes with the user. Write them as JSON in the scratchpad (`mode` flow or free, `states`, `initial`, `final`, `transitions`: status → list of statuses) and pass `--option workflow=@<file>`.
     - `text` options: free text, for example the prefix of local ids.
     - `timezone`: the time zone of the dates written in the notes (IANA name, `Europe/Madrid`). The default is this machine's; propose it, and ask only if the vault is shared with machines in another zone or the machine's zone is wrong (a WSL or a server in UTC). It must be the same in every system of the folder.

     Accepting every default is a valid answer: offer it as the first option.
4. Run `SYSTEMS install <id> --path <path> --new|--adopt [--description ...] --option key=value ... --dry-run`. Explain the planned changes in plain words and ask for confirmation.
5. Run the same command without `--dry-run`. The system's own setup steps (`post_install`) run at the end and print what they generated. Then:
   - If the instance already has notes, offer the system's first step. For `docs`, that is building the index with the `docs:index` skill. Its skills only exist in the next session, so the user can ask there.
   - Tell the user the plugin loads in the next session started with `copilot_setup` or the `copilot` alias. If `check_copilot_config` reports the alias as outdated, fix it first with the `install-update-copilot-config` skill.

## Change the options of an installed system

To add priorities, change the areas or switch to another status workflow:

1. Run `SYSTEMS configure <id> [--path <path>] --option key=value ... --dry-run`. The option types work as when installing.
2. Show the changes and apply them without `--dry-run` once the user agrees. The system regenerates what depends on the options, for example the status diagram.
3. Handle the warnings it prints. After a workflow change, it lists the tasks whose status no longer exists: move each one to a new status with the system's skill, agreeing it with the user.

The language can't change this way: the notes would need a migration.

## Update

Run this after a `git pull` of `~/.copilot`, or when the session context or `check_copilot_config` reports pending updates.

1. `SYSTEMS status --json`: lists the instances that have `pending_migrations`.
2. For each instance, apply its migrations in order:
   1. Read the migration's `MIGRATION.md`. Explain what changes and which notes it touches.
   2. If the instance's history is `claude-commits`, save a restore point: `SYSTEMS snapshot <id> --path <path> -m "Before migration X.Y.Z"`. With any other history, suggest the user back up or commit first.
   3. Run `SYSTEMS migrate <id> --path <path> --dry-run`, show what it would do and ask for confirmation. Then run it without `--dry-run`. It applies the migrations that ship a `migrate.py` and stops at the first manual one.
   4. For a manual migration, do the steps of its `MIGRATION.md` yourself. Explain each edit and follow the system's permissions. Then run `SYSTEMS mark-migrated <id> --path <path> --version X.Y.Z`, and run `migrate` again for the rest.
   5. If the history is `claude-commits`, end with `SYSTEMS snapshot` and a message that names the migration.
3. If `migrate` says the instance is newer than the system, the repo on this machine is behind: update it first with `install-update-copilot-config`.

## Repair

- **Plugin not enabled**: `SYSTEMS enable <id>`.
- **Instance folder not found**: ask whether it moved or was deleted.
  - Moved: `SYSTEMS uninstall <id> --path <old>`, then `SYSTEMS install <id> --path <new> --adopt`. The instance keeps its config and its version.
  - Deleted: `SYSTEMS uninstall <id> --path <old>`.
- **Folder without instance config**: uninstall that path and install it again with `--adopt`.

## Uninstall

Run `SYSTEMS uninstall <id> [--path <path>] --dry-run`, explain the plan, then run it without `--dry-run`. It unregisters the instance, removes its permissions and, if no instance is left, disables the plugin. Nothing inside the instance is deleted. Tell the user so: removing the notes is their decision and a manual step.

## Rules

- Don't edit `systems.machine.json`, the instance configs or `settings.machine.json` by hand. Use `SYSTEMS`.
- Never overwrite or delete the user's files. The tool refuses to; don't work around it.
- New sessions pick up plugin changes. After installing, enabling or updating a system's logic, say so.
