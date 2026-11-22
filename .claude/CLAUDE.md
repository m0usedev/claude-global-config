# Maintaining this repo (claude-global-config)

This file only loads when Claude is opened inside `~/.claude`. The root `CLAUDE.md` is the global one and loads in every project, so rules about maintaining this repo go here, not there.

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

`claude_tools` builds its list of commands from each script's docstring (the first string in the file), so the docstring is that command's help. When you add or change a script in `scripts-tools/tools/`:
- Keep its docstring accurate and in Spanish: a one-sentence summary first, then `Uso:` with every subcommand and parameter. Scripts built with argparse also show their `--help`.
- Run `python3 scripts-tools/tools/claude_tools.py --check`. `check_claude_config` warns about commands without a docstring.
- Print through `_style` (`import _style as style`) so every command looks the same, and keep machine-readable output (`--json`, hook output) free of styling. Files starting with `_` are shared modules, not commands.
- Update the commands table in `README.md`.
- When a command is added, renamed or removed, update the command names in the `description` of `skills/claude-config-guide/SKILL.md`. It lists them so the skill triggers on questions about any of them. Do the same if a new kind of config file or feature appears, and add it to the skill's "Where to look" table.
