---
name: open
description: Open one of the user's tasks to work on it. Loads the task note, its parent and its relations into context, and keeps the note up to date while working (checklist, technical summary, status changes with their reason, related tasks, logbook entries). Use when the user says they are going to work on a task, names a task id or title as the current work, or asks to continue, resume or pick up a task.
---

# Work on a task

`TASKS` = `python3 ~/.copilot/systems/tasks/scripts/tasks.py`. `SYSTEMS` = `python3 ~/.copilot/scripts-tools/internal/systems.py`. If you haven't read the instance's `.claude/CLAUDE.md` in this session, read it: it has the field names and the sections in the instance's language. Write the note in the instance's language.

## 1. Load it

1. `TASKS show <ref> --json`. The ref can be an id, part of the title or a path. If several tasks match, ask which one.
2. Read the whole note. If its description is empty (tasks from before it was required), propose one line from the summary and set it with `TASKS set <ref> description="..."` after the user's OK.
3. If it has a parent, read only the parent's summary section.
4. Read the remote note (`<id> <remote note name>.md`) only when the work needs it.
5. `TASKS order <ref>` shows whether it waits for open dependencies. For a parent task, it shows the order of its subtasks.
6. If the docs system is installed and the task has projects, list what is documented about them, without reading the notes: `python3 ~/.copilot/scripts-tools/internal/notes.py meta <docs folder> --recursive --term <project> --fields <description field>,<type field>` (field names in the docs vault's `.claude/CLAUDE.md`). Mention in the summary of step 2 the notes that bear on the task (known errors, analyses of the process), and read one only when the work needs it.
7. Look at the other files in the task's folder. If it holds the documents of a workflow that keeps its own design, steps or working memory (for example the analysis, evolutivo, change log and memory of the evolve-process-flow skill), read the working memory and the status of the design. Use them in the next step, and offer to continue with that workflow.

## 2. Tell the user where it stands

In three to five lines:
- What the task is.
- Its status and the reason.
- What is left in each area (the pending part of the technical summary and the unticked items of the checklist).
- What is blocking it, if anything.
- Where the workflow documents of step 1.6 stand, if there are any.

If the user starts working and the task is in its initial status, propose moving it to the working status with a reason. Apply it with `TASKS set-status <ref> --to <status> --reason "<reason>"` once they agree.

If the logbook system is installed, open today's note (`python3 ~/.copilot/systems/logbook/scripts/logbook.py today`) and log the start with `… log "<what you start>" --task <id>`. Say so in one line.

## 3. Keep the note up to date while working

Update the note at milestones: a commit, a finished part, a decision, the end of the session. Not after every edit.

- **Checklist**: tick the steps as they get done and add the new ones you find.
- **Technical summary**, in the area that changed:
  - Under the done subsection, write concisely what changed: files or modules, branch, commit, PR.
  - Under the pending subsection, keep what is left with the context needed to continue, so another session can pick it up from there. Remove items as they get done. When the task ends, only the summary of what was done remains.
- **Analysis**: it is the user's. If the approach changes, propose the change; don't rewrite it silently.
- **Apply section**: when the work needs deployment steps (migrations, configuration, the order in which to release the services), add them as a checklist in order.
- **Workflow documents**: when the documents of step 1.6 already hold the design and the steps, don't copy them into the note. The checklist keeps high-level milestones that link to them, the apply section links to their steps and change log, and the analysis gets links to them only with the user's OK. The workflow's own skill says how its documents and the note fit together; follow it.
- **Status**: when it changes (blocked, in review, done), propose the change with its reason and apply it with `TASKS set-status` after the user's OK. Never edit the status or its reason by hand: the script checks the workflow and writes the history. If the user already changed it by hand (in Obsidian), TASKS reports it: ask them why and record it with `TASKS set-status <ref> --record --reason "<why>"`, which checks the change and writes its history line with the date of their edit.
- **Other fields**: change priority, due date, contacts, projects and relations with `TASKS set <ref> field=value`.
- **Related tasks**: after a status change, run `TASKS relations <ref>`.
  - If all the subtasks of the parent are now in a final status, propose closing the parent.
  - If the task is done, tell the user which dependents are now unblocked.
  - If it got blocked, propose noting it in the pending part of its dependents.
- **Logbook**, if installed: log the moments that matter (a decision, a problem, a part finished, a status change) with `… log "<what happened>" --task <id>`.
- **History**: if the instance's `history` is `claude-commits`, end each update with `SYSTEMS snapshot tasks -m "<id>: <what changed>"`. If the logbook is in the same folder, that commit includes it. If it is in another one, also run `SYSTEMS snapshot logbook -m "…"`.
