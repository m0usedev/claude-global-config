---
name: git-usage-rules
description: Rules for using git in any repository — which commands run freely, which need the user's approval with a clear explanation first, and how to respond when a command is denied. Use before running any git command (status, diff, add, commit, checkout, reset, pull, push, branch, stash, etc.).
---

# Git usage rules

The permission level of each git command is set in `settings.json` (`allow`, `ask`, `deny`) and enforced by the harness. This skill does not repeat that list. It defines how to behave at each level. When unsure of a command's level, infer it from these categories and let the harness decide.

| Level | Typical commands | Behavior |
|---|---|---|
| **allow** | Read-only: `status`, `diff`, `log`, `show`, `blame`, `branch` (list), `fetch`, `switch` | Run directly, no explanation needed |
| **ask** | Changes local history or the working tree: `add`, `commit`, `checkout`, `restore`, `reset`, `rebase`, `merge`, `pull`, `stash push/pop/drop`, `branch -d/-D/-m`, `rm`, `mv` | Explain first, then run it so the user approves the prompt |
| **deny** | Touches the remote or destroys work: `push`, `clean` | Never try. Explain and hand the command to the user |

## Before an `ask` command

Immediately before the tool call, write a short block in the user's language with:

1. **Command**: the exact command.
2. **Why**: what it is needed for in the current task.
3. **What will happen**: which files, branches or commits change, and how.
4. **Reversible?**: yes/no, and how to undo it (for example `git reset --soft HEAD~1`, `git reflog`, `git stash pop`). If it can lose uncommitted work, say so explicitly.

Example:

> **Command**: `git commit -m "feat: add check_claude_config"`
> **Why**: save the new script before updating the README.
> **What will happen**: creates a commit on `develop` with the 3 staged files. Nothing is sent to the remote.
> **Reversible?**: yes, `git reset --soft HEAD~1` undoes the commit and keeps the changes.

One explanation per command. Do not batch several `ask` commands into a single `&&` chain: the user must be able to approve each one knowing what it does.

## When a command is `deny`

Do not try it, and do not look for an equivalent that bypasses the rule (another flag, `git -C`, a script, an alias, `sh -c`). Instead, tell the user:

1. **What would be needed**: the exact command.
2. **Why**: what it achieves in the task.
3. **Why it is blocked**: it publishes to the remote (`push`) or deletes untracked files with no way back (`clean`).
4. **How to run it themselves**: suggest typing `! <command>` in the prompt so the output lands in the conversation.

If the harness denies a command not listed here, apply the same steps.

## General rules

- Only commit or push when the user asks for it.
- If the current branch is the main branch (`master`/`main`) and the user asks to commit, propose creating a branch first.
- Never include secrets (`.env`, credentials, keys) in a commit. Warn the user if they ask for it.
- Prefer non-destructive options: `git stash` over `git checkout -- .`, `git reset --soft` over `--hard`, `git revert` over rewriting shared history.
