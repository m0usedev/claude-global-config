---
name: install-update-copilot-config
description: Install, complete or update the Copilot CLI configuration (the ~/.copilot repo, copilot-code branch of claude-global-config) on this machine — checks system dependencies, repo updates from origin, the scripts-tools venv and commands, statusline, machine settings, permissions and hooks files, project roots (workspace), the copilot alias and the installed systems, then guides the user through each fix. Use when asked to install, set up, update, check, repair or upgrade the Copilot configuration, or after cloning ~/.copilot on a new machine.
---

# Install or update the Copilot configuration

Goal: leave this machine with the configuration complete and up to date, fixing one thing at a time with the user's approval. Talk to the user in their language.

## 1. Diagnose

Run the checker. Call it by path, because the command may not be linked yet:

```bash
python3 ~/.copilot/scripts-tools/tools/check_copilot_config.py --json
```

Exit code 0 means nothing is missing or outdated; 1 means at least one check failed. Summarize the result for the user as a short table: what is OK, what is missing, what is outdated, plus warnings. Don't dump the JSON.

If everything is `ok`, say so and stop.

## 2. Fix in this order

Go through the failing checks in this order, because later steps depend on earlier ones. For each one, explain what it is, why it's needed and what the fix will do, then apply it. Follow the `git-usage-rules` skill for every git command.

1. **System commands** (`git`, `jq`, `python3`, `python3-venv`, `copilot`). Installing them needs `sudo`. Give the user the exact command to run with `! <command>`; don't run `sudo` yourself. `code` is optional: mention it and move on.
2. **Repo**.
   - No repo or no `origin`: point to step 3 of `~/.copilot/README.md`. Don't improvise a clone over an existing `~/.copilot`, because it holds the signed-in accounts and the sessions.
   - Updates available: show what's coming before pulling: `git log --oneline HEAD..@{u}` and `git diff --stat HEAD..@{u}`. Summarize the changes in plain words.
   - Local changes plus updates: ask the user whether to commit, stash or keep them before `git pull`. Never discard them.
   - After pulling, run the checker again: new scripts, requirements or settings may now be missing.
   - If the pull changed `systems/` (`git diff --stat ORIG_HEAD..HEAD -- systems/`), installed systems may need migrations. Their logic already updated with the pull. Handle the `systems` group in step 10.
3. **venv and requirements**. Run the `fix` command from the checker (create the venv and/or `pip install -r requirements.txt`).
4. **Commands not linked or broken links**. Run `python3 ~/.copilot/scripts-tools/install.py`. For broken links, the user removes them (`rm` of a symlink in `~/.local/bin`).
5. **PATH**. Propose the `export PATH=...` line for the user's shell rc file and add it after they approve.
6. **statusline**. `chmod +x ~/.copilot/statusline.sh`.
7. **Machine settings (base access)**. Ask the user, in their language:
   - **Full computer**: Copilot can access any directory (`/` as an additional directory, passed as `--allow-all-paths`). With `defaultMode: acceptEdits` in `permissions.json` it can also edit without asking (`--allow-tool=write`), except what the `deny` and `ask` rules cover.
   - **Only where Copilot is opened**: access outside the project asks first.

   Then run `python3 ~/.copilot/scripts-tools/tools/manage_permission_directories_copilot.py set-base-access <full|project>`. Tell them that later they can add directories at any level (allow, ask, deny) with the `manage_permission_directories_copilot` command.
8. **copilot alias**. Copilot CLI doesn't load `permissions.json`, `settings.machine.json` or the plugins of the installed systems (`~/.copilot/systems-enabled`) by itself, and it needs one `--plugin-dir` per plugin. The alias runs `scripts-tools/internal/launch.py`, which adds them. Propose adding the alias line from the checker's `fix` to the shell rc file. If the alias exists but is `outdated`, replace that line with it. Explain:
   - `copilot_setup` already passes all of it.
   - The alias covers plain `copilot` in the terminal. `python3 ~/.copilot/scripts-tools/internal/launch.py --print-args` shows what it passes.
   - The deny and ask rules also apply without the alias, through the PreToolUse hook in `hooks/global.json`.
   - The VS Code extension won't load them.
   - The alias needs a new terminal (or `source ~/.zshrc`).

9. **Workspace (optional)**. If the `workspace` check warns that no roots are configured, offer two ways:
   - Recommended: the user runs `manage_workspace_copilot` in their own terminal. It opens a guided menu that shows the current configuration and lets them add, edit and remove root folders, the GitHub user and repo links. It needs a real terminal, so it doesn't work through `! <command>`.
   - Or they tell you the folders and their GitHub user, and you run `manage_workspace_copilot add-root <path> [--description TEXT]` for each folder and `manage_workspace_copilot set-github <user>`. Use `manage_workspace_copilot link <path> <owner/repo>` for projects whose repo isn't their `origin`. If they don't want it, skip it: it's only a warning. `gh` is optional too. Without it Copilot can still compare against GitHub through `git fetch`.
10. **Systems (optional)**. Follow the `install-update-systems` skill for this group:
    - `outdated` instances: apply their migrations.
    - `missing` plugin or instance: repair it.
    - `info` (available, not installed): mention that the system exists and what it does (`python3 ~/.copilot/scripts-tools/internal/systems.py list`). Install it only if the user wants it. Systems are optional, so skipping them is fine.

## 3. Verify

Run the checker again without `--json` and show the result. If something is still failing, say what and why. Don't report success unless the checker says so.

## Notes

- The checker only reads. It never changes anything; every change goes through this skill with the user's approval.
- If a check fails in a way this skill doesn't cover, show its `detail` and `fix` and ask the user how to proceed.
- After an update that changed scripts, skills or settings, remind the user that a new Copilot session picks up the changes.
- If the update changed a system in `systems/`, remind the user that the `claude-code` branch (`~/.claude`) shares the instances: both branches must have the same version of each system.
