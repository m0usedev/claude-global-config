---
name: analyze-process-flow
description: Analyze end to end how a process, function, endpoint or job works across every project it touches (front ends, back ends, databases, configuration, jobs, queues) and write an analysis document, with a summary and a sequence table, then the process cycle told in execution order with where each piece of code lives. Use when the user wants to understand how something works from start to finish, asks for an analysis or the end-to-end flow of a feature or process, or needs the analysis that comes before an evolutivo (a change to an existing process, see evolve-process-flow).
---

# Analyze a process end to end

Goal: a document that lets the user follow a process from its entry point to its end, in the order things happen, always knowing where they are and where the code is. Ground each verified statement in code or other evidence you inspected, and distinguish source code from what is deployed or observed at runtime. Talk to the user in their language.

Files of this skill:
- `references/writing-rules.md`: how to write the document. Read it before writing.
- `templates/analysis.md`: the document template.

## Modes

- **Plain analysis**: the user wants to understand how something works. Show only the code that is essential. The document goes to the documentation vault.
- **Analysis for an evolutivo**: the analysis comes before a change to the process. Ask in one line what change is planned. Besides the essential code, show the code of the parts the change may affect or that are critical for it. The document goes to the evolutivo's folder (the task's folder), where the evolutivo documents will live.

If the request doesn't make the mode clear, ask at the start.

## 1. Understand the request

- Which process, where it starts (a screen, an endpoint, a job, a function), what the user wants to know, and the mode.
- If there is a task in the tasks system, read it: `python3 ~/.copilot/systems/tasks/scripts/tasks.py show <ref> --json`, then the note.
- If an analysis of the same process already exists, update it instead of writing a duplicate: refresh its analysis data, rewrite the sections whose code changed, and tell the user what changes before saving.

## 2. Find the projects

- The current project and the projects of the workspace (`manage_workspace_copilot projects`, or `~/.copilot/workspace.machine.json`).
- Other projects follow "Working across projects" in the global `copilot-instructions.md`: read their rules first and stay read-only.
- A project that isn't on this machine: if it is on GitHub, make a shallow clone in the scratchpad and treat it as read-only reference. Otherwise record it as a gap and ask the user.
- Record the branch and short commit of each project for the analysis data (`git -C <project> rev-parse --abbrev-ref HEAD`, `git -C <project> rev-parse --short HEAD`), following the git-usage-rules skill.

## 3. Trace the flow

Follow the real calls from the entry point: front end → HTTP call → endpoint in the back end (search for the route in the other project) → services → database (models, queries, migrations) → configuration (which keys are read) → queues, jobs, events → the response back to the caller.

- Read the code. Don't infer behavior from names.
- When the flow crosses many files, a search subagent, if the session has one, can locate the code. Read the parts you will write about yourself.
- If a missing piece could change a conclusion or the evolutivo scope, ask the user as soon as you identify it. List the exact query key, configuration, caller, job, or other artifact you need, the relevant environment or version, and what it will verify. Reuse an existing copy if the user confirms it matches the active version. Ask for the smallest useful evidence, such as the active SQL or a sanitized payload, never credentials or personal data.
- Continue tracing what you can independently. Read and incorporate the evidence the user provides before saving the analysis as complete. If evidence is still missing after the skeleton is agreed, ask for it before saving. If the user cannot provide it, save or close with that material gap only when the user agrees; explain its impact in "Puntos no verificados". Do not treat an accepted input as proof that the caller sends it, or a candidate query as proof that it is deployed.
- In evolutivo mode, note the parts the planned change may affect or that are critical for it: they get more code in the document.

## 4. Confirm the skeleton

Before writing the details, show the user:
- The sequence table: the sequences in order, one line each.
- The projects, databases and tables or collections involved.

The user corrects the scope here. Don't write the document until they agree.

## 5. Write the document

Use `templates/analysis.md` and follow `references/writing-rules.md`. Write in the destination's language (the `language` of the vault or the instance), or in the user's language if there is none. In the docs system the metadata is created by its script (see step 6); elsewhere, if the destination's conventions use frontmatter, add it following them.

## 6. Save it

**Plain analysis**: in the documentation vault. Check which systems are installed with `python3 ~/.copilot/scripts-tools/internal/systems.py status --json`.
- With the docs system, follow the docs:docs skill (it defines `DOCS` and the rules; `NOTES` = `python3 ~/.copilot/scripts-tools/internal/notes.py`; the field names are in the vault's `.claude/CLAUDE.md`):
  1. **Before writing**, look for what is already documented about the process, its projects and its technologies, reading by levels: the group indexes, then `NOTES meta <vault> --recursive --term <project> --fields <description field>` for each project the analysis crosses. A project's term comes from its code folder: `NOTES catalog current --cwd <project folder>` (by its repo or folder name). An existing analysis of the same process is updated, not duplicated.
  2. **Atomization**: a part of the analysis that an existing note already explains (a table, a known error, a configuration) is linked, not copied. If an existing note would use a part of the analysis as it is, propose extracting that part to its own note, in the group of its concept.
  3. **Propose** the title (`Análisis - <proceso>`), the group (the one of the process or its business area; a new group only when there is none), the `description` (what the process does, in one line) and the catalog values: every project the analysis crosses in the projects field and its main technologies in the technologies field. Values must be catalog terms (`NOTES catalog list <catalog>`); a missing one is created only with the user's consent.
  4. **Create** it after the user approves: `DOCS new --title "Análisis - <proceso>" --group <group> --description "..." --type <the analysis type of the vault's note_types: análisis / analysis> --field <projects field>=<p>,<p> --field <technologies field>=<t>,<t> --source <repo or path> --body-file <file>`. The body file is the document without its title line. DOCS assigns the id and dates and updates the index: don't edit indexes by hand.
  5. Snapshot if the vault's history is `claude-commits`.
- Without the docs system, ask the user where to save it. File name: `Análisis - <proceso>.md`.

**Analysis for an evolutivo**: in the evolutivo's folder.
- With a task: its folder, next to the note (`Tareas/<id> <title>/`; the path comes from `tasks.py show <ref> --json`).
- Without a task: offer to create one with the tasks:new skill (type `evolutivo` if the instance has it). Without the tasks system, ask for the folder.
- Snapshot if the instance's history is `claude-commits`: `python3 ~/.copilot/scripts-tools/internal/systems.py snapshot tasks -m "<id>: análisis de <proceso>"`.
- The task note's analysis section belongs to the user: don't edit it. Offer to link the document from it.

## 7. Close

Give the path of the document and list what was left unverified. In evolutivo mode, the next step is the evolve-process-flow skill.
