---
name: estimate-task-time
description: Estimate how long a task will take the user working together with Copilot, from a task they describe, a task note of their systems (file path or obsidian:// URL), or both. Weighs the user's own analysis above the task description, reads the current project to size the work, checks the installed tasks, logbook and docs systems for related work and current workload, and gives a total with a comfortable margin plus a short explanation of why. Use when the user asks how long a task will take, to estimate, size or time-box it, or how much time to ask for or commit to.
---

# Estimate how long a task will take

Goal: a time the user can commit to without getting caught short, built from evidence and explained in a few lines. The user does the task with Copilot's help. Talk to the user in their language.

This skill only reads. Don't edit the task note, the project or any system instance unless the user asks afterwards (for example, to write the estimate into the note), and then follow that system's editing rules.

## 1. Gather the task

Sources, from most to least reliable:

1. **The user's own analysis**: what they wrote in their message, or an analysis section in the task note (approach, steps, affected parts, risks). If it is a minimally valid analysis, it wins over the task description: the user knows the real scope better than whoever wrote the task.
   - If the task's folder holds an evolutivo of the evolve-process-flow skill (`Evolutivo - <nombre>.md`, with its analysis, change log and memory), it is the most complete analysis there is: the user designed and approved it. Estimate from it, above the note's analysis section.
2. **The task description**: the message or the note (title, description, acceptance criteria, linked issues).
3. **Your own analysis** of the project (step 2).

When the analysis and the description disagree, estimate from the analysis and point out the difference in one line.

**Reading a task note:**
- A file path: read it.
- An `obsidian://open?vault=<name>&file=<path>` URL: URL-decode it, find the vault among the instances listed by `python3 ~/.copilot/scripts-tools/internal/systems.py status --json` (the vault name is its folder name), and read `<vault>/<path>` (add `.md` if missing). `obsidian://open?path=<absolute path>` points directly to the file.
- A web URL (an issue, a ticket): `gh issue view` / `gh pr view` for GitHub, or fetch the page. If it needs a login you don't have, ask the user to paste the content.
- Follow the links in the note that look relevant (parent task, spec, related notes), not all of them.
- Look at the other files in the task's folder: design documents such as an analysis or an evolutivo live there, next to the note.

If what you have is too vague to estimate (you can't tell what "done" means), ask at most two short questions. Otherwise estimate with explicit assumptions instead of asking.

## 2. Size the work in the project

Look at the code the task touches, read-only and in proportion to the task: a small fix needs a few files, a feature needs the area it lives in. Find:
- Which files, modules or layers change, and how many.
- Whether there is similar code to follow, or the approach is new.
- Tests: do they exist, do they need writing, how are they run.
- Dependencies on other people, services, data, reviews or deploys you can't control.
- Unknowns: things you couldn't verify. Each one adds risk.

If the task belongs to another project, follow the "Working across projects" rules of the global `CLAUDE.md`: read its rules and stay read-only.

**With an evolutivo**, size the work from its documents and check the code only where they leave doubts:
- The sequences by suffix: `(modificado)`, `(reemplazado)`, `(nuevo)` and `(eliminado)` carry work; `(sin afectar)` doesn't.
- The peripheral processes in scope, each like one more changed sequence.
- The steps to apply: who does each one (`Copilot` or `Claude`, `Tú`, `Juntos`), the ⏸ sync points (waiting on the user or on others, which adds calendar time more than effort) and the check steps.
- The change log: how many configuration and database changes, and in how many environments, since each environment is a separate application and verification.
- How far the design is: rows still `Pendiente`, `En debate` or `Por aclarar` mean design work left (count it in the analysis phase) and more uncertainty. Steps already ticked are done work: estimate only what is left, and say so.

## 3. Look in the installed systems

Check which systems are installed with `python3 ~/.copilot/scripts-tools/internal/systems.py status --json`. Before searching an instance, read its `<instance>/.claude/CLAUDE.md`: it describes the structure. Skip a system silently if it isn't installed.

- **Tasks system**: the task itself and its status, tasks that depend on it or block it, subtasks, and what the user has in progress or due soon. Similar past tasks of the same project: `TASKS list --project <project> --json` (an alias of the project works too).
- **Logbook system**: entries about similar past work (how long it actually took, what went wrong) and what the user has been working on lately. Find the days by their metadata before reading any: the days that worked on a similar task or on the project (`NOTES meta <logbook folder> --recursive --where <tasks field>=<task> --fields <summary field>`, or `--term <project>`), then read only those days.
- **Docs system**: notes about the area the task touches, known gotchas. Read by levels: `NOTES meta <docs folder> --recursive --term <project> --fields <description field>,<type field>` (or `--term <technology>` for unknown technology), and read the body only of the notes whose description bears on the task (errors and analyses first).

`NOTES` = `python3 ~/.copilot/scripts-tools/internal/notes.py`, `TASKS` = `python3 ~/.copilot/systems/tasks/scripts/tasks.py`. `<project>` is the task's project or, for a task described in chat, the term of the code project you are in (`NOTES catalog current`, found by its repo or folder name). The field names are in each instance's `.claude/CLAUDE.md`, in the instance's language. When the three systems share a vault, one `NOTES meta <vault> --recursive --term <project>` lists everything about the project at once.

Use this for two things: to calibrate the estimate with real past durations, and to tell the effort (hours of work) from the calendar time (when it can be done, given what else is on the user's plate). Report calendar time only when the workload makes it differ from the effort.

## 4. Build the estimate

Estimate by phases. Each phase gets a realistic time, not the best case.

| Phase | What it covers | Effect of working with Copilot |
|---|---|---|
| **Analysis by the user** | Understanding the problem, reading the context, deciding the approach before starting. Always counts. If the user already did a valid analysis, count only a short review of it. | Little. Copilot can help explore, but the user has to understand and decide. |
| **Implementation** | Writing the code, config or content. | The biggest saving, but moderate: the user reads, understands and corrects what Copilot writes, and iterates. Count about 25–40% less than doing it alone, not more. |
| **Testing and debugging** | Writing and running tests, trying it for real, fixing what fails. | Small. Running things, waiting and real-environment debugging take the same time. |
| **Closing** | Review, PR, docs, deploy, telling whoever needs to know. Include only what the task really needs. | Little. |

Don't over-shorten because of Copilot. Being honest about the parts Copilot doesn't speed up matters more than the saving.

**Margin.** Add a comfortable margin on top of the sum for incidents, interruptions and surprises, based on how uncertain the task is:

| Uncertainty | When | Margin |
|---|---|---|
| Low | Known code, clear scope, similar work done before | +30–40% |
| Medium | Some unknowns, new parts, dependencies on others | +50–60% |
| High | Unclear scope, unknown code or technology, external dependencies | +75–100%, and say what would reduce it |

For small and medium tasks, take the upper end of the range and then round up: their fixed costs (context switching, setup, interruptions, the review round) weigh more relative to their size, and they are the ones most often underestimated. Round the final figure up to a convenient unit: 30 minutes below half a day, half days below a week, days above. Assume about 6 focused hours per working day unless the user says otherwise.

## 5. Answer

Keep it short. In this order:

1. **The figure to commit to**, with the margin already included, in one line. Add the calendar time if the workload makes it different.
2. **Breakdown**: a small table with each phase and its time, the margin as a separate line, and the total.
3. **Why**: three to five bullets. Which sources you used and which weighed most (the user's analysis, the note, the code, the logbook), what makes it take this long, and the main risks behind the margin.
4. **Assumptions** and what would change the estimate, only if there are any that matter.

If a system that isn't installed would have made the estimate better (for example, a logbook with past durations), say so in one line at the end.
