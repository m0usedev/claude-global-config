---
name: claude-config-guide
description: Answer questions about the user's own Claude Code setup (claude-global-config, the ~/.claude repo) from any project — what it contains and how it works: the scripts-tools commands (claude_setup, claude_tools, check_claude_config, manage_workspace, manage_permission_directories, code_claude, support_tools, hello_world) and the internal utilities Claude and the hooks use (scripts-tools/internal: systems, workspace, toolbox, notes), their parameters and output, the custom skills, the installable systems (~/.claude/systems: docs, tasks and logbook, their options, install, migrations, instances, scripts, shared vault and shared catalogs, time zone, notes edited by hand and vaults shared between machines or WSL), the rule to read notes metadata first, global CLAUDE.md rules, permissions (allow/ask/deny), settings.json vs settings.machine.json, hooks, the workspace of project roots and GitHub repos, unlock/lock of other projects, the statusline and installation. Use when the user asks how something of their Claude configuration works, what a command does, why Claude behaves a certain way, or where something is configured.
---

# Guide to the user's Claude configuration

The user's Claude Code configuration is the git repo `~/.claude` (claude-global-config). This skill tells you where to look so you can answer questions about it from any project. Answer in the user's language.

## Where to look

Read only what the question needs. Start from the main README, which documents everything, and go to the source when you need the exact behavior.

| Topic | Read |
|---|---|
| Overview, structure, installation, every feature | `~/.claude/README.md` |
| Commands: list, installed or not, what they do | run `claude_tools` (or `python3 ~/.claude/scripts-tools/tools/claude_tools.py` if it isn't linked) |
| One command's usage and parameters | `claude_tools <command>`, then its source in `~/.claude/scripts-tools/tools/<command>.py` |
| Installing the scripts | `~/.claude/scripts-tools/README.md`, `~/.claude/scripts-tools/install.py` |
| Shared output styling of the scripts | `~/.claude/scripts-tools/tools/_style.py` |
| Internal utilities (what Claude, the hooks and the systems run; not in the PATH) | `claude_tools --internal`, then `~/.claude/scripts-tools/internal/<name>.py` |
| Shared modules of the scripts (paths, workspace, systems, catalog of commands and skills, notes and frontmatter, shared catalogs of a vault) | `~/.claude/scripts-tools/tools/_*.py` |
| Reading notes by levels (metadata first) and the shared catalogs (projects, technologies, contacts...), and how the current project is matched to its catalog term (by repo or folder name, no paths in the vault) | The "Reading notes" rule of `~/.claude/CLAUDE.md`, `python3 ~/.claude/scripts-tools/internal/notes.py`, `~/.claude/scripts-tools/tools/_shared_catalogs.py`, `project_here` in `~/.claude/scripts-tools/tools/_workspace.py`, `~/.claude/systems/README.md` |
| Dates and time zone of the notes, notes edited by hand and their review across machines (`.claude/note-hashes.txt`, `.gitattributes`, WSL) | `~/.claude/scripts-tools/tools/_dates.py`, `ChangeTracker` in `~/.claude/scripts-tools/tools/_notes.py`, `~/.claude/systems/README.md`, the "Instalables" part of `~/.claude/README.md` |
| Rules Claude follows in every session (language, git, working across projects) | `~/.claude/CLAUDE.md` |
| Rules for maintaining the repo itself | `~/.claude/.claude/CLAUDE.md` |
| Permissions, hooks, statusline, language, effort | `~/.claude/settings.json` |
| What belongs to this machine only (base access, extra directories) | `~/.claude/settings.machine.json` (not versioned, may not exist) |
| Project roots, GitHub user, repo links | `manage_workspace list`, `~/.claude/workspace.machine.json` (not versioned, may not exist) |
| Custom skills | `~/.claude/skills/<name>/SKILL.md` (ignore `skills/synced/`, it isn't the user's) |
| What Claude is told each session about the commands, skills and systems | `python3 ~/.claude/scripts-tools/internal/toolbox.py context`, the "Toolbox" rule of `~/.claude/CLAUDE.md` |
| Installable systems: what exists, manifest, skills, migrations | `~/.claude/systems/README.md`, `~/.claude/systems/<id>/system.json` |
| What a system does with the notes (create tasks, change statuses, logbook days…) | `~/.claude/systems/<id>/skills/*/SKILL.md`, `~/.claude/systems/<id>/scripts/<id>.py` (`--help`) |
| Systems installed on this machine and their instances | `python3 ~/.claude/scripts-tools/internal/systems.py status`, `~/.claude/systems.machine.json` (not versioned) |
| One instance: language, options, data version, rules | `<instance>/.claude/systems/<id>.json`, `<instance>/.claude/CLAUDE.md` |
| State of the installation on this machine | `check_claude_config --no-fetch` (add `--json` to parse it) |
| Recent changes | `git -C ~/.claude log --oneline -15`, `git -C ~/.claude status` |

If the docs and the code disagree, the code is the truth. Say so in your answer, so the user can fix the docs.

## Rules

- **Read-only.** `~/.claude` is another project here: follow the "Working across projects" rules of the global `CLAUDE.md`. If the answer leads to a change, describe it and suggest doing it in a Claude session opened in `~/.claude`. There, `.claude/CLAUDE.md` loads, and its rules (languages, keeping the docs in sync) apply. Only change it from here if the user explicitly asks and unlocks it.
- **Don't run commands with side effects to find an answer.** Running them would do something instead of explaining it:
  - `claude_setup` starts Claude, `code_claude` opens VS Code and `support_tools` opens the browser.
  - `manage_workspace` and `manage_permission_directories` without arguments open interactive menus, and their other subcommands change files.
  - `check_claude_config` runs `git fetch` unless you pass `--no-fetch`.

  To learn what they do, use `claude_tools <command>` or read the source. Safe to run: `claude_tools`, `claude_tools --internal`, `check_claude_config --no-fetch`, `manage_workspace list`, `manage_workspace projects`, `manage_permission_directories list`, `toolbox.py context`, `systems.py list` or `systems.py status` (the other `systems.py` subcommands change files), and `notes.py meta` or `notes.py catalog list` / `check` / `current`.
- **Don't print secrets.** Never read or quote `~/.claude/.credentials.json`, and don't dump `history.jsonl`, `projects/` or `sessions/` (they're Claude Code's own data, not part of the config).

## How to answer

- Go straight to the point: what it does, how to use it, and the exact command or file.
- Cite the file and line where the behavior lives (`~/.claude/scripts-tools/tools/manage_workspace.py:123`), so the user can open it.
- For "why does Claude do X?" questions, look for the rule in `CLAUDE.md`, a skill, a permission in `settings.json` or a hook. Name which one it is.
- If something isn't installed or configured on this machine (`check_claude_config` says so), say so and give the fix it suggests.
