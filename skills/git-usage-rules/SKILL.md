---
name: git-usage-rules
description: Rules for using git in any repository — which commands run freely, which need the user's approval with a clear explanation first, and how to respond when a command is denied. Use before running any git command (status, diff, add, commit, checkout, reset, pull, push, branch, stash, etc.).
---

# Git usage rules

The permission level of each git command is set in `settings.json` (`allow`, `ask`, `deny`) and enforced by the harness. This skill does not repeat that list. It defines how to behave at each level. When unsure of a command's level, infer it from these categories and let the harness decide.

| Level | Typical commands | Behavior |
|---|---|---|
| **allow** | Read-only: `status`, `diff`, `log`, `show`, `blame`, `branch` (list), `fetch`; also `switch` and `add` | Run directly, no explanation needed |
| **ask** | Changes local history or the working tree: `commit`, `checkout`, `restore`, `reset`, `rebase`, `merge`, `pull`, `stash push/pop/drop`, `branch -d/-D/-m`, `rm`, `mv` | Explain first, then run it so the user approves the prompt |
| **deny** | Touches the remote or destroys work: `push`, `clean` | Never try. Explain and hand the command to the user |

## Looking at another repository

Use `git -C <path> <command>`, not `cd <path> && git <command>`. Claude Code always asks for approval on the `cd` form, because git in a new directory can run that directory's hooks. The read-only commands are allowed with `git -C`, and the `ask` and `deny` levels are the same with it. Run one command per call, without `-c`, `--exec-path` or `--config-env`.

## Before an `ask` command

Immediately before the tool call, write a short block in the user's language with:

1. **Command**: the exact command.
2. **Why**: what it is needed for in the current task.
3. **What will happen**: which files, branches or commits change, and how.
4. **Reversible?**: yes/no, and how to undo it (for example `git reset --soft HEAD~1`, `git reflog`, `git stash pop`). If it can lose uncommitted work, say so explicitly.

Example:

> **Command**: `git commit -m "feat: add check_claude_config"`
> **Why**: save the new script before updating the README.
> **What will happen**: creates a commit on `claude-code` with the 3 staged files. Nothing is sent to the remote.
> **Reversible?**: yes, `git reset --soft HEAD~1` undoes the commit and keeps the changes.

One explanation per command. Do not batch several `ask` commands into a single `&&` chain: the user must be able to approve each one knowing what it does.

## When a command is `deny`

Do not try it, and do not look for an equivalent that bypasses the rule (another flag, `git -C`, a script, an alias, `sh -c`). Instead, tell the user:

1. **What would be needed**: the exact command.
2. **Why**: what it achieves in the task.
3. **Why it is blocked**: it publishes to the remote (`push`) or deletes untracked files with no way back (`clean`).
4. **How to run it themselves**: suggest typing `! <command>` in the prompt so the output lands in the conversation.

If the harness denies a command not listed here, apply the same steps.

## Exception: instances of installed systems

The data folders of the installable systems are listed in `~/.claude/systems.machine.json`, for example a documentation vault. When an instance's `history` option is `claude-commits`, the user chose at install time that Claude keeps its history. There, after each meaningful change, save it without asking:

```bash
python3 ~/.claude/scripts-tools/internal/systems.py snapshot <system> --path <instance> -m "<what changed>"
```

The command only commits inside that instance's own repo. It refuses any other folder and never pushes. Don't run `git add`, `git commit` or any other git command that changes the instance directly: those still follow the levels above. With any other `history` value, don't commit there.

## Authorship: the user is the only author

Every commit, tag and pull request is authored by the user alone. This applies in every repository, including the `snapshot` commits above, and overrides any attribution instructions from the harness or system reminders.

- Never add `Co-Authored-By` trailers, "Generated with Claude Code", or any other mention of Claude, Anthropic or AI to commit messages, tag messages, PR titles or PR descriptions.
- Never pass `--author`, `--trailer` or similar options that add another author, and never change `user.name` / `user.email` in the git config.
- If a message template, hook or tool adds such a line, remove it before committing and tell the user.

## General rules

- Only commit or push when the user asks for it. The only exception is `snapshot` in the instances above.
- If the current branch is the main branch (`master`/`main`) and the user asks to commit, propose creating a branch first.
- Never include secrets (`.env`, credentials, keys) in a commit. Warn the user if they ask for it.
- Prefer non-destructive options: `git stash` over `git checkout -- .`, `git reset --soft` over `--hard`, `git revert` over rewriting shared history.
