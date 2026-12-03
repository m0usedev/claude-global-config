---
name: close
description: Close the user's logbook day. Reviews what is still unticked with the user, writes the closing with each pending item and why, the summary and the list of contents, and marks the day closed so the next day carries the pending items over. Use when the user says they are done for the day, asks to close the day or the logbook, or when the session context says the last day was not closed.
---

# Close the day

`LOGBOOK` = `python3 ~/.copilot/systems/logbook/scripts/logbook.py`. If you haven't read the instance's `.claude/CLAUDE.md` in this session, read it. Write in the instance's language. For a day other than today, add `--date YYYY-MM-DD` to every command.

1. **See what is open.** Run `LOGBOOK pending --json` and read the day's note (checklist, small tasks, journal) to understand how the day went.
2. **Decide each unticked item with the user.** Use one AskUserQuestion or a short list. For each item:
   - **Done**: tick it with `LOGBOOK done "<text>"`.
   - **Moves to the next day**: it needs its status and why, for example "half done, waiting for Ana's answer".
   - **Dropped**: say so in the reason.

   When the journal makes the reason obvious, propose it.
3. **Tasks.** If the tasks system is installed and the day changed the status of a linked task, propose updating it following tasks:tasks: a reason, and the user's OK.
4. **Write the summary and the contents.** The summary is one or two lines. The contents are a short list of what the day had: topics, tasks touched, small tasks.
5. **Close the note:**

   ```bash
   LOGBOOK close --summary "<summary>" --content "<item>" --content "<item>" \
     --pending "<item> — <status and reason>" --pending "…"
   ```

   It refuses to close while there are unticked items without a `--pending`. Every item left over is explained.
6. **Save.** If the instance's `history` is `claude-commits`: `python3 ~/.copilot/scripts-tools/internal/systems.py snapshot logbook -m "<date>: closed"`.
7. **Tell the user** what carries over to the next day.
