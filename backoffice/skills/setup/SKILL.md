---
name: setup
description: One-time setup of the backoffice plugin in the current project - writes .claude/backoffice.json, creates the bugs and features folders with empty backlogs, git-excludes the state folder and adds the background agents' permissions to .claude/settings.local.json. Run by the user as /backoffice:setup; run it again to change the configuration.
disable-model-invocation: true
---

# Backoffice setup

Goal: one run leaves the project ready. The background agents that write the documents cannot answer permission prompts, so everything they need is granted here.

## 1. Detect

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/setup.py" detect
```

It prints JSON: `checkout` (main checkout, also from a worktree), `config_exists`, the proposed `config`, `unknown` (keys git cannot tell), `tracker_keys_in_branches`, `existing_backlogs` (rows per kind) and the available `languages`. A legacy `sources` list comes back converted to `agent_tools`, which is then listed in `unknown`.

## 2. Settle the unknowns

Ask only for what `unknown` lists, plus the tracker, with `AskUserQuestion`. Put detected values first. Use a second call if more than four questions remain.

| Key | Meaning | How to ask |
|---|---|---|
| `home_platform` | This repository's platform, e.g. `backend`; its plans are `plan.md`. It must be exactly `backend` for the delegated QA flow (a frontend session runs the app cases) | Offer the stack the repository's files show |
| `platforms` | Other platforms an entry can involve: CSV value → plan file names, e.g. `{"apps": ["android", "ios"], "web": ["web"]}`; `{}` when none | Multi-select of likely values, or none |
| `agent_tools` | Exact names of the MCP tools the background agents may call, read-only (the guard denies every other MCP tool to them); `[]` for none | Ask which MCP servers the agents may use. List this session's MCP servers from its tool names (`mcp__<server>__<tool>`, deferred tools included) and suggest first those for trackers and mail: Jira, Atlassian, Trello, Linear, GitHub, Outlook, Microsoft 365, Gmail. Multi-select. For each chosen server store only its read tools (get, search, list, read); never a tool that creates, edits, sends or deletes |
| `screenshots_dir` | Folder, relative to the repository root, where screenshot tools save (adbmm saves to `screenshots/`). A BM moves the screenshots a session took for an entry into its `evidences/` on the next document event | Offer `screenshots` first; another folder only if the project's screenshot tool saves elsewhere. Must not be inside the docs root |
| `branches` | `integration` (merges land first) and `release` (production) | Only when listed in `unknown` |
| `tracker` | `key_regex` for references, `none` placeholder for entries without one | Confirm Jira-style keys when `tracker_keys_in_branches` has some; otherwise ask whether they use a tracker. Without one, keep the default regex: every entry then uses the `none` placeholder |

Keep every other proposed value. Defaults: folders `bugs` and `features`, docs root `docs`, state folder `.backoffice`, language `es` (the only one with templates). When `config_exists`, show the current values and ask only what the user wants to change.

## 3. Apply

Pass the final configuration on stdin:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/setup.py" apply <<'EOF'
{ ...final config JSON... }
EOF
```

It checks the input and the existing files before writing anything, then:
- writes `.claude/backoffice.json`, with `board_port`: a random free port in 8701-8799 the first time, then kept for good (leave it out of the input, or pass the existing value);
- creates `<docs_root>/<folder>/backlog.csv` per kind (an existing backlog is kept and validated);
- adds the state folder, the screenshot folder, and `settings.local.json` unless git already ignores it, to `.git/info/exclude`;
- in `.claude/settings.local.json`: `Edit` on both kind folders, the chosen `agent_tools`, and the docs root and state folder in `additionalDirectories` (worktree sessions use the main checkout's tree). Rules from a previous configuration that no longer apply are removed.

`bm.py` calls need no rule: the plugin's guard hook allows its exact commands, except `bm.py queue requeue|drop`, the user's override of stuck BM work, which it always asks the user for.

- `refused: ...` (exit 1): fix the value it names and run `apply` again. On "cannot write" from a worktree, ask the user to run setup from the main checkout.
- Exit 2: the sandbox protects the settings file. Make the printed changes in it with Edit (Read it first; create it if missing).

## 4. Report

Relay the apply output in a few lines. Then:
- `needs fixing` lines: the existing backlog has entries that do not match the procedure. List them; fix them only if the user asks, through `bug-handoff` / `proposal-handoff` events, never by editing the CSV.
- `warning` lines: a previous folder still holds files; the user decides where they go.
- `.claude/backoffice.json` is project configuration: suggest committing it. `settings.local.json` and the state folder stay personal.
- `/status` shows the local settings are loaded; no restart is needed.
- The live board runs at the URL on the `written` line while a session is open in the project; the user can bookmark it.
- From now on: report or pick a bug or feature in plain words; the session records it and background agents write the documents at the end of each turn.
