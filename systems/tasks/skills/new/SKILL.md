---
name: new
description: Create a task in the user's tasks system (one Obsidian note per task). Asks only for the missing required fields, offers the existing values, contacts and projects, creates the note and writes its summary. Use when the user asks to create, add, register or note down a task, ticket, issue or piece of work, or pastes a task from Jira or another tool to track it.
---

# Create a task

`TASKS` = `python3 ~/.copilot/systems/tasks/scripts/tasks.py`. The instance path is in the session context. If you haven't read the instance's `.claude/CLAUDE.md` in this session, read it: it has the field names and the sections in the instance's language. Talk to the user in their language. Write the notes in the instance's language.

## 1. Gather what the user already said

From their message take the title, what it is about (the **description**: one line, required), the URL and external id (for example `PROJ-123` from a Jira link), the due date, and whether it is part of a bigger task or must wait for another one. Don't ask for what you already have.

## 2. Get the options

- `python3 ~/.copilot/scripts-tools/internal/systems.py status tasks --json`: the instance `options` give the allowed `priorities`, `task_types`, `difficulties` and the `workflow` (statuses and initial status).
- `TASKS contacts --json` and `TASKS projects --json`: the existing contacts and projects, with their description and aliases.

## 3. Ask only what's missing

Use one AskUserQuestion with the missing ones, existing values first:

- **Priority** and **task type**: required. Choose from the instance lists.
- **Contacts**: at least one. Offer the existing ones, each with its description (who they are), so the user recognises them. A name the user gives may be an alias ("Ana" for "Ana López"): TASKS resolves it to the term, so don't treat it as new. A really new name needs the user's consent; create it with `TASKS new-contact "<name>" --description "<who they are>" [--alias <short name>]` before the task (better than `--create-missing`, which leaves it without a description). For a personal task, suggest a contact note for the user themselves.
- **Projects**: optional. If you are working in a code project, `python3 ~/.copilot/scripts-tools/internal/notes.py catalog current` gives its term (found by its repo or folder name): propose it. If it has none, offer to create one with `TASKS new-project "<name>" --from <project folder> --description "<what it is>"`. That links the code project to its tasks, so its tasks show up in the session context on every machine.
- **Description**: required. Write it yourself from what the user said, in one line (it shows in lists, the session context and searches): don't ask for it unless the request says nothing about the task.
- **Difficulty**: leave the default (the first value, "not decided") unless the user says it.
- **Status**: the initial status, unless the work already started. In that case pass `--status` and a `--reason`.

## 4. Create it

```bash
TASKS new --title "<title>" --description "<one line: what it is about>" --priority <p> --type <t> --contact "<c>" \
  [--project "<p>"] [--url <url> --id <ID>] \
  [--due YYYY-MM-DD] [--parent <ref>] [--depends-on <ref>] [--create-missing] --json
```

If it fails because of an invalid value or a missing contact, fix the value with the user and run it again. Don't work around the validation.

## 5. Fill it in

- **Summary section**: two to five lines on what the task is about, in the user's words.
- **Checklist section**: if the user gave steps, add them in order, with subtasks indented.
- **Analysis**: only if the user gives one. It is their analysis.
- **Remote task**: if the task has a URL, copy its description and comments into the note `<id> <remote note name>.md` next to the task. Use the content the user pasted or what you can read (for example `gh issue view` for GitHub). For pages you can't read, ask the user to paste them.

## 6. Finish

- If the instance's `history` is `claude-commits`: `python3 ~/.copilot/scripts-tools/internal/systems.py snapshot tasks -m "<id>: created"`.
- If the logbook system is installed and the user will work on it today, offer to add it to today's checklist (logbook:today).
- Tell the user the id and the note, and that `/tasks:open <id>` loads it to start working.
