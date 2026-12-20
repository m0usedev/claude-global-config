---
name: evolve-process-flow
description: Design an evolutivo (a change to an existing process) together with the user, starting from its end-to-end analysis, and then apply it. Walks the process sequence by sequence deciding with the user what is changed, removed or added and why, shows the exact text for approval before writing anything, finds the peripheral processes the change really affects, and leaves the evolutivo document, the steps to apply it with the points where the user must act, and a change log of configuration, database and deployment changes with before, after and rollback. Use when the user wants to plan, design, resume or apply an evolutivo, an enhancement or a change to an existing process or feature.
---

# Design and apply an evolutivo

An evolutivo is a change to a process that already exists. It is designed with the user, phase by phase of the process, on top of an end-to-end analysis made with the analyze-process-flow skill. Then it is applied by following the agreed steps. Talk to the user in their language. Write the documents in the destination's language (the `language` of the instance), or in the user's language if there is none.

Files:
- `templates/evolution.md`: the evolutivo document.
- `templates/change-log.md`: the change log.
- `templates/memory.md`: Copilot's working memory.
- `~/.copilot/skills/analyze-process-flow/references/writing-rules.md`: the narrative rules (order, paragraphs, nesting and locations, links, code blocks). The evolutivo sections follow them, with the differences in "Writing the evolutivo sections".

If the evolutivo's folder already has `Evolutivo - <nombre>.md`, go straight to "Resume in another session".

## Principle: the user supervises and approves

- Nothing counts as settled without the user's explicit approval: the updated analysis, every design decision, the peripheral processes that enter the scope, the steps and the change log. A sequence only becomes `Decidido` when the user says yes.
- The user can bring their own ideas at any time. Weigh them honestly (pros, cons, risks) and, if you see a problem, say so before accepting them.
- **Show before writing.** Each time a part is decided, before saving anything, show the user the exact text as it will be in its section, plus everything you will add at the same time elsewhere: the table row, change log entries, steps, changes to the analysis. Write it only after they approve it or after adding or removing what they ask for. That way, when they open the document they already know how it is worded.
  - This covers everything that goes into the design documents: sequences, peripheral processes, steps, change log and updates to the analysis, also during the apply phase (the real "before" value you capture, an adjustment to a section).
  - Mechanical updates need no preview: ticking a step, moving a state to `En debate`.
  - The working memory needs no preview either: it is for Copilot, and the user can read it whenever they want.

## Documents

All of them go in the evolutivo's folder: the task's folder if there is a task, otherwise the folder chosen for it.

- `Análisis - <proceso>.md`: the up-to-date analysis the evolutivo is built on.
- `Evolutivo - <nombre>.md`: the design.
- `Registro de cambios - <nombre>.md`: configuration, database and deployment changes, with before, after and rollback.
- `Evolutivo - <nombre> - memoria.md`: Copilot's working memory, to resume the work.

If the instance's history is `claude-commits`, snapshot after each saved change: `python3 ~/.copilot/scripts-tools/internal/systems.py snapshot tasks -m "<id>: <what changed>"`.

`NOTES` = `python3 ~/.copilot/scripts-tools/internal/notes.py` (reads the metadata of notes without their body; `--term` keeps the notes that link a catalog term or one of its aliases, in any property; `--where` filters by a field value). The field names to use with it (projects, type, description, tasks, summary) are in each instance's `.claude/CLAUDE.md`, in the instance's language.

## Phase A: preparation

1. **Task**: the one the user names or the one open in the session. If there is none, offer to create it with the tasks:new skill (type `evolutivo` if the instance has it). Without the tasks system, ask for the folder. Agree a short name for the evolutivo. Read the task note: whatever the user wrote in its analysis section (how they would do it, ideas, constraints) is their input for the design.
2. **Starting analysis**: it must be in the evolutivo's folder and up to date.
   - If it is already there, use it.
   - If it exists elsewhere (for example, a plain analysis in the documentation vault), copy its body (not its metadata) to the evolutivo's folder, fixing its relative links to other notes for the new location, bring it up to date there and add the code that is critical for the evolutivo. The original stays where it is; offer to update it there too. To find it in the docs system: `NOTES meta <vault> --recursive --where <type field>=<analysis type> --fields <description field>`, or the group index of the process.
   - If there is none, make it first with the analyze-process-flow skill in evolutivo mode.
   - The user reviews and approves every change to the analysis.
3. **Is the analysis current?** Compare the commits in its analysis data with the current ones of each project (`git -C <project> log --oneline <commit>..HEAD -- <files the analysis cites>`, following git-usage-rules). If those files changed, tell the user and bring the analysis up to date, with their approval, before going on.
4. **Understand the evolutivo**: what is wanted, why, acceptance criteria and constraints (compatibility, what happens to existing data, deadlines). Ask only what is missing.
5. **Scope at a glance.** Add this section just after the document header and before the process summary. Use a table with one row per component that requires a change: a project, application, API, database, external system or infrastructure component.
   - Start with **Component**, **Code**, **Configuration** and **Database and queries**. Adapt the columns to the work: for example, add **Network and infrastructure** when domains, DNS, IP addresses, firewalls or certificates need to be reviewed or applied separately.
   - When a cell has several points, start each one with `- ` and separate the points with `<br>` so they appear on their own lines without breaking the Markdown table row. Do not use `<ul>` or `<li>` or run the points together with commas or semicolons. Preserve that separation in the user preview, including in the terminal.
   - Name what is added, changed or removed and where: code or endpoints, configuration keys, tables and columns, migration scripts, or new or updated queries. For a remote query, give its key, where it is published and which component uses it. Do not list the same change in multiple cells. Use “No changes” for a confirmed absence of changes and “To confirm” when information is missing. Where useful, list important components reused unchanged and exclusions below the table.
   - Present the scope as provisional at the start. Update it alongside decisions that change it, and show the text before saving it. Link to the design and change log where relevant; do not copy SQL, application steps or rollback instructions into the scope.
6. **Skeleton**: create the evolutivo document from `templates/evolution.md` with the header, the provisional scope, the summary with the table (every row `Pendiente`), one section per sequence of the analysis with its original title and in the same order, and the empty peripheral and steps sections. Create the memory from `templates/memory.md`.

## Phase B: design, sequence by sequence

1. Go through the sequences **in order, without skipping any**. For each one:
   1. The current situation in two to four lines, with a link to its section of the analysis.
   2. Your proposal: what is changed, removed or added, where and why; alternatives only when there really are some, with their pros and cons; and a recommendation. Take into account what the user wrote in the task note's analysis section, and say so when your proposal differs from it. If the sequence is not affected, say why in one line.
   3. Discuss it with the user: their ideas and doubts. If an external piece of data or decision is missing, the state is `Por aclarar`, with the question written in the section.
   4. Once the how is decided, show the preview: the section as it will be (title with its suffix), its sequence table row, and any changes to the scope or change log. Write it after the user approves.
   5. **Detect peripheral processes**: if the decision touches something shared (a table, a field, a DTO, an endpoint, an event, a configuration key, a shared function), search the workspace projects for who else uses it, and note in the memory only the candidates with a concrete reason. If the docs system is installed, also look at what is documented for the affected projects (`NOTES meta <vault> --recursive --term <project> --fields <description field>`; a project's term from its folder: `NOTES catalog current --cwd <project folder>`): other analyses and notes that describe processes using the same piece. Read the body of a note only when its description points to the shared piece. Don't stop the user with them: they are evaluated in phase C. Exception: if one calls into question the decision just taken, tell the user right away.
2. New sequences go in their place within the order.
3. Steps to apply that come out of a decision are noted in the memory. The ordered list is written in phase D, when all the decisions are known.
4. Save the document and the memory after every decision.

**Title suffixes.** They are added when the sequence is decided; a `Pendiente` title has no suffix.
- `(sin afectar)`: the evolutivo doesn't touch it. It stays in its place with one or two sentences of what it does and a link to its section of the analysis, so the process can still be read in sequence.
- `(modificado)`: it stays, with changes at some points.
- `(reemplazado)`: it still plays the same role in the flow, but its current form is discarded entirely and done another way. Tell the new form and what is removed.
- `(nuevo)`: it didn't exist.
- `(eliminado)`: it disappears. Tell what is removed, why, and what happens to whatever depended on it.

**States**: `Pendiente` (not studied yet), `En debate`, `Por aclarar` (missing data or an external decision) and `Decidido`. A `(sin afectar)` sequence is also `Decidido`, because the user approved it too.

## Phase C: peripheral processes (at the end of the design)

1. With the design of the main process complete, go over the candidates in the memory and search again with the changes now defined (exactly which tables, fields or contracts change).
2. **Present only the ones that can really be affected**, each with where it is and the concrete reason: what it uses and how the change affects it. Don't list every use in the code, nor the ones clearly not affected.
3. What can't be searched from here (other teams' systems, database objects that aren't in any repo, external integrations) is mentioned only when there are signs it exists, and asked about.
4. The user decides which ones enter the scope. Each one is worked like a sequence (proposal, discussion, preview, approval) and gets its own subsection, with a suffix, under "Procesos periféricos".
5. If one forces rethinking a sequence already decided, that sequence goes back to `En debate` and is reviewed the same way.

Verdicts in the peripheral table: `Afectado`, `A estudiar` and `Descartado` (after studying it, it turns out not to be affected; give the reason).

## Phase D: close the design

1. Check that nothing is left in `Pendiente`, `En debate` or `Por aclarar`; that the peripheral processes are evaluated and the ones in scope are designed; that every change outside the code has its change log entry; and that every step of the user has its sync point.
   - Check the scope against the approved sequences, peripheral processes and change log. Resolve any “To confirm” items and present the final table for approval before closing the design. Mark the scope as approved once the user confirms it.
2. Write the ordered list of steps and complete the change log, and get the user's approval.
3. If there is a task, bring its note in line with "The task note": offer to add the links and the milestones. The note's analysis section belongs to the user: don't touch it without their OK.

## Phase E: apply (when the user says so)

1. Requirement: the design is closed, or the user explicitly accepts applying only part of it.
2. Follow the steps in order. Your own steps follow the usual rules: coding-rules for the code, git-usage-rules for git, and the global rules (ask and unlock) to change another project.
3. At a ⏸ step: stop, tell the user exactly what to do and which change log entry it is, and wait for their confirmation.
4. Before a configuration or database change, capture the real "before" value of the environment in the change log (read it yourself if you have access, otherwise ask the user to paste it). Afterwards, fill in "Aplicado" and how it was verified.
5. **Checks**: test everything you can (tests, build, calls to the endpoint, queries if you have access) and tell the user what you tested and with what result, showing the relevant output. What you can't test yourself becomes a step for the user.
6. Tick each step when it is done and update the memory.
7. If something doesn't fit the design while applying it: stop, discuss it and update the evolutivo's section before going on. The document never falls behind what was applied.
8. If there is a task, keep its note up to date as the tasks:open skill says, with the split of "The task note": tick milestones, not steps; the technical summary by area; snapshot. Log the milestones in the logbook if it is installed.
9. At the end, the original analysis (for example, the one in the documentation vault) no longer describes the process as it is. Offer to update it with the new behavior. In the docs system, follow the docs:docs skill: update its body, review its `description` and catalog fields (new projects or technologies the evolutivo brought), apply the atomization rule to what is added, then `DOCS touch` and snapshot.

## The task note

The task note is the dashboard of the work and the evolutivo documents hold the detail. Nothing is written in both places:

| Section of the task note | In a task with an evolutivo |
|---|---|
| Summary (`# Tarea`), history | As usual. |
| Analysis (`# Análisis`) | The user's own ideas, if they write any, plus links to the analysis and the evolutivo document. The design is not copied here. It belongs to the user: add the links only with their OK. |
| Checklist (`# Tasks`) | High-level milestones, each with its link: analysis done, design closed, peripheral processes reviewed, applied in each environment. Not a copy of the steps. |
| Apply (`# Aplicar tarea`) | A link to the evolutivo's steps and to the change log, instead of repeating them. |
| Technical summary (`# Resumen técnico`) | As usual: what was done per area (files, branch, commits, PR). Under pending, one short line that points to the memory. |

The section names come from the instance's `.claude/CLAUDE.md`, in the instance's language.

## Writing the evolutivo sections

- **Title**: the original title from the analysis plus its suffix.
- **Introduction**: it shows the **final state**: what is left after the change, without what is removed. New items are marked "(nuevo)": `tablas contrato, cuenta_contrato (nuevo)`.
- **Content: the focus is the changes, not retelling the analysis.** Follow the process in order, as in the tour, but stop only at the points that change: "aquí X pasa a ser Y porque…", "esto se elimina porque…", "aquí se añade… porque…". Always with the why. Of the current behavior, at most a short mention when it is needed to understand the change, with a link to the analysis. Don't tell how it used to be done.
- **Marks**: paragraphs that change something start with **Cambio:**, paragraphs that add something with **Nuevo:**, and a paragraph that only removes something with **Se elimina:**.
- **Code**: the final code of what changes, right after its paragraph. New or changed lines are marked with a trailing comment in the language's syntax (`# nuevo`, `# cambio`). No `diff` blocks, so the old code doesn't appear. New files with the path where they will be created.
- **Database and configuration**: the DDL or the new value in a block, and a link to its change log entry.
- Links between sections point to the sections of the evolutivo document itself, in both directions, as the writing rules say.

## Steps to apply

An ordered checklist. Each step says:
- **Who**: `Copilot`, `Tú` or `Juntos`. A step marked `Claude` (written from Claude Code, which shares these documents) is also yours.
- **Where**: project, database, environment or system.
- **What**: with a link to the evolutivo's section or to the change log entry.
- **⏸** when Copilot can't go on until the user does something (push a change, run a script, deploy).
- Check steps too: tests, an end-to-end test, reviewing a log. When done, the step notes what was tested and the result.

## Change log

Only what git doesn't revert: configuration, database (schema and data), environment variables, infrastructure, deployments. One entry per change with an id (`C1`, `C2`…), following `templates/change-log.md`. During the design, "Cómo estaba antes" is filled in from what the repo says. Before applying each change, the real value of the environment is captured, because that is the one needed to roll back. If the value differs per environment, record one per environment.

## Working memory

`Evolutivo - <nombre> - memoria.md` is for Copilot and isn't part of the design. It holds:
- Where we are: phase, current sequence or step, next step.
- What is being discussed and which options are on the table.
- The user's ideas, preferences and criteria stated during the discussion (for example, "prefers not to touch the front end").
- The peripheral candidates detected in phase B, with their reason.
- Open questions and who has to answer them.
- The why of decisions from the conversation that don't fit in the document (why an alternative was discarded).
- The steps to apply noted during phase B.
- A short log of each session.

Update it at every milestone and at the end of each session.

## Resume in another session

1. Read the evolutivo document, the memory and the change log.
2. If there is a task, open it as the tasks:open skill says.
3. If the logbook is installed, find the days that worked on the task by their metadata first: `NOTES meta <logbook folder> --recursive --where <tasks field>=<task note name> --fields <summary field>`. Read those days, and `grep` the logbook for the evolutivo's name only for notes written without linking the task.
4. Tell the user in three to five lines where things stand, then continue: from the first sequence that isn't `Decidido` or, if the evolutivo is being applied, from the first unticked step.
