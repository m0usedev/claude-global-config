---
name: copilot-config-guide
description: "Answer questions about the user's own Copilot CLI setup (the copilot-code branch of claude-global-config, the ~/.copilot repo) from any project. Covers the scripts-tools commands (copilot_setup, copilot_tools, check_copilot_config, manage_workspace_copilot, manage_permission_directories_copilot, code_copilot, support_tools_copilot, hello_world_copilot), the internal utilities used by hooks and Copilot (systems, workspace, toolbox, permissions, launch, notes), the custom skills, the installable systems (docs, tasks, logbook: options, install, migrations, instances, scripts, shared vault and shared catalogs, time zone, notes edited by hand and vaults shared between machines or WSL), the rule to read notes metadata first, global copilot-instructions.md rules, permissions (permissions.json, PreToolUse guard, copilot alias flags), settings.json vs settings.machine.json, hooks, the workspace of project roots and GitHub repos, unlock/lock of other projects, the statusline and installation. Use when the user asks how something of their Copilot configuration works, what a command does, why Copilot behaves a certain way, or where something is configured."
---

# Guide to the user's Copilot configuration

The user's Copilot CLI configuration is the git repo `~/.copilot`: the `copilot-code` branch of `claude-global-config`. The `claude-code` branch, in `~/.claude`, is the same configuration for Claude Code. This skill tells you where to look so you can answer questions about it from any project. Answer in the user's language.

## Where to look

Read only what the question needs. Start from the main README, which documents everything, and go to the source when you need the exact behavior.

| Topic | Read |
|---|---|
| Overview, structure, installation, every feature | `~/.copilot/README.md` |
| Commands: list, installed or not, what they do | run `copilot_tools` (or `python3 ~/.copilot/scripts-tools/tools/copilot_tools.py` if it isn't linked) |
| One command's usage and parameters | `copilot_tools <command>`, then its source in `~/.copilot/scripts-tools/tools/<command>.py` |
| Installing the scripts | `~/.copilot/scripts-tools/README.md`, `~/.copilot/scripts-tools/install.py` |
| Shared output styling of the scripts | `~/.copilot/scripts-tools/tools/_style.py` |
| Internal utilities (what Copilot, the hooks and the systems run; not in the PATH) | `copilot_tools --internal`, then `~/.copilot/scripts-tools/internal/<name>.py` |
| Shared modules of the scripts (paths, workspace, systems, catalog of commands and skills, hooks, permissions, notes and frontmatter, shared catalogs of a vault, dates) | `~/.copilot/scripts-tools/tools/_*.py` |
| Reading notes by levels (metadata first) and the shared catalogs (projects, technologies, contacts...), and how the current project is matched to its catalog term (by repo or folder name, no paths in the vault) | The "Reading notes" rule of `~/.copilot/copilot-instructions.md`, `python3 ~/.copilot/scripts-tools/internal/notes.py`, `~/.copilot/scripts-tools/tools/_shared_catalogs.py`, `project_here` in `~/.copilot/scripts-tools/tools/_workspace.py`, `~/.copilot/systems/README.md` |
| Dates and time zone of the notes, notes edited by hand and their review across machines (`.claude/note-hashes.txt`, `.gitattributes`, WSL) | `~/.copilot/scripts-tools/tools/_dates.py`, `ChangeTracker` in `~/.copilot/scripts-tools/tools/_notes.py`, `~/.copilot/systems/README.md`, the "Instalables" part of `~/.copilot/README.md` |
| Rules Copilot follows in every session (language, git, working across projects, permissions, reading notes) | `~/.copilot/copilot-instructions.md` |
| Rules for maintaining the repo itself | `~/.copilot/.github/copilot-instructions.md` |
| Settings: statusline, co-author trailer, memory | `~/.copilot/settings.json` |
| Footer: agent mode, context percentage, account-wide credits, reset and cache | `~/.copilot/statusline.sh`, `~/.copilot/statusline.py`, the Statusline section of `~/.copilot/README.md` |
| Permission rules (allow / ask / deny) and how they apply | `~/.copilot/permissions.json`, `~/.copilot/scripts-tools/tools/_permissions.py`, `python3 ~/.copilot/scripts-tools/internal/permissions.py check <tool> <command or path>` |
| Hooks (context each session, permission and workspace guards) | `~/.copilot/hooks/global.json`, `~/.copilot/scripts-tools/tools/_hooks.py` |
| What the `copilot` alias passes (plugins, directories, permission flags) | `python3 ~/.copilot/scripts-tools/internal/launch.py --print-args` |
| What belongs to this machine only (base access, extra directories) | `~/.copilot/settings.machine.json` (not versioned, may not exist) |
| Project roots, GitHub user, repo links | `manage_workspace_copilot list`, `~/.copilot/workspace.machine.json` (not versioned, may not exist) |
| Custom skills | `~/.copilot/skills/<name>/SKILL.md` |
| What Copilot is told each session about the commands, skills and systems | `python3 ~/.copilot/scripts-tools/internal/toolbox.py context`, the "Toolbox" rule of `~/.copilot/copilot-instructions.md` |
| Installable systems: what exists, manifest, skills, migrations | `~/.copilot/systems/README.md`, `~/.copilot/systems/<id>/system.json` |
| What a system does with the notes (create tasks, change statuses, logbook days…) | `~/.copilot/systems/<id>/skills/*/SKILL.md`, `~/.copilot/systems/<id>/scripts/<id>.py` (`--help`) |
| Systems installed on this machine and their instances | `python3 ~/.copilot/scripts-tools/internal/systems.py status`, `~/.copilot/systems.machine.json` (not versioned) |
| One instance: language, options, data version, rules | `<instance>/.claude/systems/<id>.json`, `<instance>/.claude/CLAUDE.md` |
| State of the installation on this machine | `check_copilot_config --no-fetch` (add `--json` to parse it) |
| Recent changes | `git -C ~/.copilot log --oneline -15`, `git -C ~/.copilot status` |

If the docs and the code disagree, the code is the truth. Say so in your answer, so the user can fix the docs.

## Rules

- **Read-only.** `~/.copilot` is another project here: follow the "Working across projects" rules of the global instructions. If the answer leads to a change, describe it and suggest doing it in a Copilot session opened in `~/.copilot`. There, `.github/copilot-instructions.md` loads, and its rules (languages, keeping the docs in sync) apply. Only change it from here if the user explicitly asks and unlocks it.
- **Don't run commands with side effects to find an answer.** Running them would do something instead of explaining it:
  - `copilot_setup` starts Copilot, `code_copilot` opens VS Code and `support_tools_copilot` opens the browser.
  - `manage_workspace_copilot` and `manage_permission_directories_copilot` without arguments open interactive menus, and their other subcommands change files.
  - `check_copilot_config` runs `git fetch` unless you pass `--no-fetch`.

  To learn what they do, use `copilot_tools <command>` or read the source. Safe to run: `copilot_tools`, `copilot_tools --internal`, `check_copilot_config --no-fetch`, `manage_workspace_copilot list`, `manage_workspace_copilot projects`, `manage_permission_directories_copilot list`, `permissions.py check`, `launch.py --print-args`, `systems.py list` or `systems.py status` (the other `systems.py` subcommands change files), and `notes.py meta` or `notes.py catalog list` / `check` / `current`.
- **Don't print secrets.** Never read or quote `~/.copilot/config.json` (signed-in accounts), and don't dump `session-state/`, `logs/` or `command-history-state.json` (they're Copilot CLI's own data, not part of the config).

## How to answer

- Go straight to the point: what it does, how to use it, and the exact command or file.
- Cite the file and line where the behavior lives (`~/.copilot/scripts-tools/tools/manage_workspace_copilot.py:123`), so the user can open it.
- For "why does Copilot do X?" questions, look for the rule in `copilot-instructions.md`, a skill, a rule in `permissions.json` or a hook. Name which one it is.
- If something isn't installed or configured on this machine (`check_copilot_config` says so), say so and give the fix it suggests.
