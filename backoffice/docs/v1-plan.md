# backoffice v1: build plan

Port of the el-pibe BM harness into this plugin. Decisions: [../POC_ANALYSIS.md](../POC_ANALYSIS.md), "Port v1 decisions". Evidence: [analysis/peer-review/2026-11-30_merged.md](analysis/peer-review/2026-11-30_merged.md).

## Platform constraints (verified in the Claude Code docs)

- Plugin agents ignore the `hooks`, `mcpServers` and `permissionMode` frontmatter fields. The write guard and the exit gate move to the plugin's `hooks/hooks.json` and filter on `agent_type`.
- Plugin components are namespaced: agents run as `backoffice:backoffice-manager-bugs`, and hook input carries that value in `agent_type`.
- `${CLAUDE_PLUGIN_ROOT}` is substituted in skill and agent bodies and in hook commands. It is not set in the Bash tool environment.
- `SubagentStart` can add context to the subagent. `SubagentStop` input has `agent_transcript_path`.
- Stop hook: `{"decision": "block", "reason": ...}` makes the main session continue; `stop_hook_active` marks the continuation; at most 8 consecutive blocks.
- A plugin cannot ship permission rules. The README lists the allow rules users add.

## Core split: script owns the CSV, agents own the documents

| Who | Does |
|---|---|
| `bm.py` (script, file lock) | Every `backlog.csv` change, entry folder creation, `closure.md`, `_finished/` moves, renames, reclassification, sync, checkpoint, board regeneration, the event queue. |
| Main session | Recognises the event and submits a packet with the facts the row needs (severity, priority, platforms, branch, closing reason). Never edits entry files or the CSV by hand. |
| BM agent | Writes and updates the entry's documents (description, diagnosis or analysis, plans, reports) from the transcript and the sources. Never touches the CSV. |

The BM no longer loads a backlog skill or validates the whole CSV, which removes the gate deadlock (D2) and every hand-made CSV edit (D3, F14).

## Flow

1. The main session loads `bug-handoff` or `proposal-handoff` and runs `bm.py submit` with the packet on stdin.
2. `bm.py submit` validates the packet (kind, entry, event allowed from the current status, required fields), then:
   - row events: applies them at once under the lock and prints the changes;
   - document events: applies the row part at once (for `new`, also creates the folder), queues the document part and prints `queued <id>`.
3. A PostToolUse hook on that Bash call stamps the queued item with the session id and transcript path. The model never sees the path (D5, masker).
4. At the end of the turn, the Stop hook groups this session's queued items by entry and blocks once with the spawn calls to make (agent, model, effort from `kinds.json`, prompt `BM HANDOFF` plus the item ids). One BM per entry; several events for one entry go to the same BM in order.
5. The BM runs `bm.py packet <ids>`, `bm.py digest <ids>` (scoped and capped digest, written to its own temp folder), fetches sources, runs the file skills, writes the documents, and hands back its report.
6. The SubagentStop gate reads the report from the agent transcript (last `SubagentHandback` input, else last text, D1). It checks the header and that the event's documents exist. On pass it commits: checkpoint, `last_update`, item done, board. A report with `Needs:` passes without committing; the main session answers through `SendMessage` and the same agent finishes.

## Events

Row events (script only, no agent):

| Event | Bugs | Proposals |
|---|---|---|
| `picked` | `created` → `diagnosis` | `created` → `analysis` |
| `planning-started` | `diagnosis` → `plan` | — |
| `implementation-started` | → `implementation`, sets `branch` (new: closes the gap after a plan approved without a branch) | same |
| `feedback-opened` / `feedback-settled` | `awaiting_feedback` yes / no | same |
| `tech-priority-set` / `tech-priority-cleared` | `technical_priority` yes / no (any non-final status, `created` included) | same |
| `merged` / `reopened` / `deployed` | as today | as today |
| `closed` | from `created`, `diagnosis`, `plan`; writes `closure.md` (reason enum + note) | from `created`, `analysis` |
| `rename` | new tracker reference: folder, row, links in the kind root | same |
| `reclassify` | moves the entry to the other kind (folder and row) | same |
| `sync` | `last_update` from file dates (never backwards), `merged` on git evidence, `_finished/` moves, attention lines | same |

Document events (row part by script, documents by the BM):

| Event | Row part | Documents |
|---|---|---|
| `new` | folder, row, `report_date` (packet or today), preliminary severity / optional priority | `description.md` |
| `diagnosis-done` / `analysis-done` | definitive severity (required) / priority (required if empty) | `diagnosis.md` / `analysis.md` |
| `plan-approved` | `platforms`; `implementation` + `branch` when the branch exists | `plan.md`, `plan-<platform>.md` |
| `plan-changed` | `platforms` if they change | annex, or direct edit of non-deliverable documents |
| `implemented` | none | `solution_report.md` / `implementation_report.md` |
| `amend` | none | corrections or late facts in named existing documents (new: replaces the ad-hoc exceptions seen in real use) |

`_finished/` rule: `deployed` with `last_update` over 48h and git evidence of the merge into both integration and release branches. `_closed/` rule: `closed` with `closure.md` in the entry folder and `last_update` over 48h (no git check); a `closed` entry still in `_finished/` moves to `_closed/`. A SessionStart hook runs a silent sync for `last_update` and moves only.

## Layout

```
backoffice/
  .claude-plugin/plugin.json
  README.md                       install, config, allow rules, worktree note
  kinds.json                      per kind: header, statuses, events, transitions, levels, board columns, model/effort
  config.example.json             el-pibe values as the example
  agents/
    backoffice-manager-bugs.md
    backoffice-manager-proposals.md
  skills/
    backoffice-format/            shared: packet, report, checkpoint, document conventions (BM-only, preloaded)
    bug-handoff/  proposal-handoff/          main session, per kind
    bug-description/ bug-diagnosis/ bug-plan/ bug-solution-report/
    proposal-description/ proposal-analysis/ proposal-plan/ proposal-implementation-report/
  hooks/
    hooks.json
    guard.py (BM and main-session rules)  stamp.py  dispatch.py  gate.py  entry_mention.py  plan_approved.py  monitor.py  session_start.py
  scripts/
    bm.py                         CLI: submit, packet, digest, images, evidence, next-annex, sync, board, validate
    config.py backlog.py bmqueue.py check_backlog.py transcript.py bmlog.py bm_report.py board.py
  templates/es/closure.md
  board/                          css, js, html template (inlined into each backlog.html)
```

## Project config: `.claude/backoffice.json`

Project name, `language` (`es` only in v1), docs root (relative to the main checkout), tracker (name, key regex, placeholder `no_jira`), branches (integration, release, remote), environments (production, development), platforms (CSV value → plan file names, e.g. `apps` → `android`, `ios`), external sources enabled, log root. Statuses, events and levels stay in the plugin's `kinds.json`: they are the procedure, not project data.

The docs root resolves to the main checkout (`git rev-parse --git-common-dir`), so worktree sessions find it. Claude Code's worktree isolation may still refuse Write outside the worktree; v1 documents adding the docs path to `permissions.additionalDirectories` (done by `/backoffice:setup`); the first live run verifies it.

## Guards

- `bm_guard.py` (PreToolUse `Write|Edit|Bash`, BM agent types only): Write and Edit only inside the entry folders of the agent's items (root as fallback); Bash only for the plugin's scripts. Fails closed.
- `main_guard.py` (PreToolUse `Write|Edit`, main session): entry files ask the user; `backlog.csv` is denied (use `bm.py`).
- Agent tool lists keep only what the procedures name: Read, Write, Edit, Glob, Grep, Bash, Skill, and the read tools of the enabled sources (Atlassian `getAccessibleAtlassianResources`, `getJiraIssue`, `searchJiraIssuesUsingJql`; Microsoft 365 `outlook_email_search`, `read_resource`).

## Phases

Status (2026-12-01): phases 1 to 5 done. Proof scripts ran on temp copies of el-pibe's docs: every row event and refusal, an 8-way parallel submit (no lost rows), submit → stamp → dispatch → guard → packet/digest/images/evidence → gate commit, nudges, monitor and report; `claude plugin validate` passes. Phase 6 (2026-12-01): el-pibe-back cleaned up, without installing the plugin.

Still open, to verify in the first live run on a project (not checkable offline): plugin agents accept `skills:` with the namespaced `backoffice:backoffice-format`; `background: true` holds for plugin agents; the Jira and M365 tool names match the user's connectors; the BM handback tool name contains "handback".

| # | Content | Proof |
|---|---|---|
| 1 | Plugin skeleton, `kinds.json`, `config.py`, `backlog.py`, `check_backlog.py` (config-driven, `closed`, `closure.md`, prefix and duplicate-slug checks, `--entry` scope), `bm.py` with lock: `submit` for all row events, `sync`, `validate` | self-test on a temp project copied from el-pibe's docs |
| 2 | Queue, `packet`, `digest` (checkpoint window, entry scope, size cap, `<=` fix), `images`, `evidence`, `next-annex`; hooks `stamp`, `dispatch`, `gate`, `bm_guard`, `main_guard`, `session_start` | hook scripts fed recorded hook inputs |
| 3 | Prompts: two agents, `backoffice-format`, two handoff skills, eight file skills, templates with the real skeletons (no sibling reads, Rule sections fixed) | review against both peer reviews' contradiction tables |
| 4 | Board generator with a `closed` column; monitoring (`bmlog`, `monitor`, `bm_report`) reading the handback; `entry_mention`, `plan_approved` (status-aware, delivered at Stop) | board rendered from el-pibe's CSVs; report run on one archived session |
| 5 | README, config example, version 0.2.0, marketplace description | — |
| 5b | `/backoffice:setup` (`setup.py detect|apply`): config, kind folders (`bugs`, `features` by default), git excludes, `settings.local.json` grants; the guard allows exact `bm.py` calls; BM work folder moved under the state folder (0.3.0) | temp repos: fresh, re-run, folder and source change, malformed settings, el-pibe config without `folders`; guard cases |
| 6 | el-pibe-back cleanup: the in-repo harness (agents, hooks, skills, scripts) and its `logs/backoffice/` runs moved to `.claude/.old/harness-2026-12-01/`; harness hooks and permissions removed from `settings.json`; agent-ownership lines removed from `CLAUDE.md`, the docs READMEs and `knowledge-base-updater`. The plugin is not installed there; el-pibe-android is untouched | harness files absent outside `.old`; no `backoffice` reference left |

## Out of v1

QA stage and headless runtime ([backlog.md](backlog.md)).
