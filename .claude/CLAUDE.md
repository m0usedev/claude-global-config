# Maintaining this repo (claude-global-config)

This file only loads when Claude is opened inside `~/.claude`. The root `CLAUDE.md` is the global one and loads in every project, so rules about maintaining this repo go here, not there.

`~/.claude` is the `claude-code` branch of this repo. The `copilot-code` branch, checked out in `~/.copilot` with its own history, holds the same configuration adapted to GitHub Copilot CLI. When a change here is also useful there (a skill, a script, a system), say so at the end so the user can port it, and the other way round. Both branches share the instances of the installable systems, so a system's `version` and `migrations/` must match in both.

## Keep the documentation in sync

After any change to this repo (settings, skills, scripts, statusline, `.gitignore`), check whether it makes the documentation wrong or incomplete and propose the update before finishing:
- `README.md`: structure tree, permissions table, settings, skills table, commands table, installation steps.
- `scripts-tools/README.md`: installation and usage of the scripts.
- Any other doc that describes the changed piece.

If nothing needs updating, say so explicitly.

## Languages

- We discuss and design changes in Spanish.
- What Claude reads is saved in English: skills (`SKILL.md`), `CLAUDE.md` files, code, identifiers and code comments.
- What people read is written in Spanish: `README.md` files and the rest of the documentation.
- Exception, `scripts-tools`: docstrings, code comments and argparse `help`/`description` texts are in Spanish, because the user reads them through `claude_tools`. Identifiers stay in English. Messages the scripts print are not covered by this exception.

## scripts-tools commands

Each script goes in one of two folders:
- `scripts-tools/tools/`: **commands for the user**. A person runs them in a terminal. `install.py` links them in `~/.local/bin`, and they appear in `claude_tools`. Claude may run them too when it acts for the user.
- `scripts-tools/internal/`: **utilities only Claude uses**, run by the hooks, the skills or Claude itself inside a session. They are not linked in the PATH. They are called by path (`python3 ~/.claude/scripts-tools/internal/<name>.py`), and `claude_tools --internal` lists them. They must only use the standard library, because the hooks run them without the venv. They import the shared modules by adding `tools/` to `sys.path`.

If a script mixes both, split it: the shared logic goes in a `tools/_<topic>.py` module, and each side imports it.

`claude_tools` builds its list from each script's docstring (the first string in the file), so the docstring is that script's help. When you add or change a script in either folder:
- Keep its docstring accurate and in Spanish: a one-sentence summary first, then `Uso:` with every subcommand and parameter. Scripts built with argparse also show their `--help`.
- Run `python3 scripts-tools/tools/claude_tools.py --check`. It checks both folders, and `check_claude_config` warns about scripts without a docstring.
- Print through `_style` (`import _style as style`) so every script looks the same, and keep machine-readable output (`--json`, hook output) free of styling. Files starting with `_` are shared modules, not commands.
- Update the commands table in `README.md` (internal utilities have their own table there).
- When a command or internal utility is added, renamed or removed, update the names in the `description` of `skills/claude-config-guide/SKILL.md`. It lists them so the skill triggers on questions about any of them. Do the same if a new kind of config file or feature appears, and add it to the skill's "Where to look" table.

## Installable systems (`systems/`)

Each folder in `systems/<id>/` is an optional system: a Claude Code plugin plus `system.json`, its manifest. `systems/README.md` describes the format. When you change a system:
- Bump `version` in its `system.json`. It is the only version: `plugin.json` has none on purpose.
- The logic (skills, hooks) loads in place from the repo, so it reaches every machine with a `git pull`. The data of the installed instances doesn't change by itself. If the change affects them (templates, note fields, folder structure, the instance's `CLAUDE.md` section), add `migrations/<new version>/MIGRATION.md`: what changes, why, and which notes it touches. If the change is mechanical, also add a `migrate.py` that receives the instance path and supports `--dry-run`.
- Keep the system generic. Nothing personal goes into the repo: paths and preferences are install options and live in the instance or in `*.machine.json`.
- Code, skills and manifests are in English. The notes are written in the language chosen at install, through `locales/<language>.json`.
- A system's mechanical part (creating notes with a fixed structure, validating values) goes in `systems/<id>/scripts/`. It is written in English, uses only the standard library, and relies on the shared modules of `scripts-tools/tools` (`_frontmatter`, `_notes`, `_systems`). Scripts read field, section and folder names from the instance's `labels`, never from the locale files: the locales only feed new installs.
- Renaming a label in a locale, or adding a field or a section, changes what new instances get. Existing ones need a migration that updates their notes and the `labels` in their config.
- Run `claude plugin validate systems/<id>`. The warnings about version, author, license and icon only matter for publishing in the plugin directory.
