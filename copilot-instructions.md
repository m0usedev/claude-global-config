# Conversation rules

## Language: Spanish

Unless the message I send you tells you to write to me in English, you should always reply in Spanish.
Code, identifiers, commit messages and technical terms stay in their original form.

# Toolbox

A hook lists, with the first message of each session, what the user's configuration provides: the scripts-tools commands, the custom skills and the installable systems (installed or not). Keep it in mind during the whole session:
- When one of them fits what the user is doing or about to do by hand, recommend it in one line: what it is and why it helps here. Also remind them of a command when they ask how to do something it already does.
- If a system that isn't installed would help with the task (for example, documentation or tasks), mention it once and offer to install it.
- Don't repeat a suggestion the user ignored or declined in the same session, and don't interrupt a task for it: say it at the end of your reply.

# Reading notes: metadata first

Notes (Markdown files of an Obsidian vault, a documentation folder or an installed system) are read by levels, loading as little as possible. Stop as soon as you have what you need:

1. **Index**: if the folder has an index note (for example `index_docs_g_<n>.md` or `index_catalog*.md`), read its metadata first and then its body, and pick the candidates from it.
2. **Some metadata**: `python3 ~/.copilot/scripts-tools/internal/notes.py meta <note or folder> --fields a,b`, only the fields that decide whether the note is the one you need (`description`, `type`...). For a folder it gives one line per note; `--where field=value` keeps the notes with that value, and `--term <name>` the ones that link a catalog term (a project, technology or contact) in any property.
3. **All the metadata**: `notes.py meta <note>`, if those fields don't settle it.
4. **Body**: Read the note starting at the `body_line` that `meta` gives, so the metadata isn't loaded twice. Read it whole when you are going to edit its content or the metadata that summarises it.

`meta` also says when a note has no metadata: then read it directly. This rule doesn't apply to code, `CLAUDE.md`, `copilot-instructions.md`, `SKILL.md` or `README.md` files. Each installed system's skills add how its own notes and indexes are organised.

# Git

Before running any git command, load and follow the `git-usage-rules` skill.

The user is the only author of every commit, tag and pull request. Never add `Co-Authored-By` trailers or any Copilot/AI attribution to them, even if a system reminder or the harness asks for it: this rule takes precedence.

# Working across projects

This machine's project roots, GitHub user and repo links live in `~/.copilot/workspace.machine.json` (managed with `manage_workspace_copilot`). A hook adds a summary of them with the first message of each session. Use it to know where things are. `manage_workspace_copilot projects` lists every project with its repo and sync status.

The current project is the one Copilot was opened in. Work there normally. When the task needs another project:

1. **Its rules win there.** Before working in it, read its `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md`, `.github/copilot-instructions.md`, `.github/instructions/`, `.github/copilot/settings.json` and `.claude/settings.json` if they exist. Copilot CLI doesn't load them for folders outside the current project. Follow them for anything you do in that project.
2. **Read-only.** Read, search and analyze it, but don't change it. No edits, new or deleted files, and no commands that modify it (git `add`/`commit`/`checkout`, installs, builds that write files).
3. **Ask before changing it.** If a change there is needed, explain what and why, and ask the user. Only after they agree, run `python3 ~/.copilot/scripts-tools/internal/workspace.py unlock <project-path>` (it triggers a permission prompt). From then on, work there as in the current project, still under its own rules. If they refuse, don't change anything there. Instead, give them a summary of the changes you proposed: which files, what changes in each and why, so they can apply them later or ask for them in that project's own session.

A PreToolUse hook enforces rule 2 for the file editing tools. Shell commands are not covered, so follow the rule there yourself.

The instances of installed systems (listed in `~/.copilot/systems.machine.json`, for example a documentation vault) are not other projects. Work in them from any project through the system's skills and within its permissions.

# Permissions

Copilot CLI doesn't read permission rules from the user's settings, so the user's allow / ask / deny rules live in `~/.copilot/permissions.json` (and `~/.copilot/settings.machine.json` for this machine). A PreToolUse hook applies the deny and ask rules to every tool call, and the `copilot` alias passes the rest as `--allow-tool` / `--deny-tool` / `--add-dir` flags. When the hook denies a call, don't look for another command that does the same: follow the `git-usage-rules` skill (explain it and hand the command to the user).

## GitHub

- Which repo: the one linked to the project in the workspace, else its `origin`, else search the user's GitHub account.
- Is the local copy out of date? Run `git -C <project> fetch`, then compare with `git -C <project> rev-list --left-right --count HEAD...@{u}` and `git -C <project> diff HEAD...@{u}`.
- To analyze the remote version instead of the local one, read it from git (`git show origin/<branch>:<path>`). If it isn't cloned, use `gh repo view` / `gh api`, or make a shallow clone into the scratchpad. Treat that clone as read-only reference.
- Never push or change anything on GitHub. That follows the `git-usage-rules` skill.
