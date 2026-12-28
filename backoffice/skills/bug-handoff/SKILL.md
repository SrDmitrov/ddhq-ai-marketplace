---
name: bug-handoff
description: Record a bug event in the backoffice (the bugs folder and its backlog). Use when a bug is reported, picked, diagnosed, its planning starts, its plan is approved or changed, its fix branch is created, its pull request opens, feedback with another platform opens or settles, it is implemented, enters QA, is merged, reopened or deployed, it goes back to diagnosis, it goes back to the backlog unworked, it ends without a code change, it gets a tracker reference, it turns out to be a proposal, its documents need late facts or corrections, or a backlog sync is asked. Also when a backoffice nudge names it.
---

# Bug handoff

You report what happened. `bm.py` applies the backlog row at once; for document events, a background agent writes the documents when your turn ends. Never edit entry files or `backlog.csv` yourself. Reading `backlog.csv` is always allowed (Read tool or a read-only command); only `bm.py` writes it. Only you submit events: the background agents write documents and cannot submit, so when the user asks to have the agents move or change an entry, submit it yourself.

## Submit

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bm.py" submit <<'EOF'
BM HANDOFF
kind: bugs
entry: <entry folder name>
event: <event>
<fields>
EOF
```

For event `new`, replace the `entry:` line with `new: <ref>_<slug>` (`event: new` is then optional) (`no_jira_<slug>` without a reference; slug in lowercase words joined by hyphens). Tell the user the result in one line. A `refused:` line means nothing changed: fix the packet, or ask the user for the missing fact.

Bug or proposal: a tracker's issue type is a hint (Bug: bug; Story, Epic or Feature: proposal). Any other type (Task, Sub-task...), or a type the content contradicts: ask the user before `new`.

Sources: the agents read only the MCP tools that setup enabled (`agent_tools` in `.claude/backoffice.json`); otherwise they take a source from the transcript. Before `new` or `amend` from a tracker issue or an email they cannot read, read the whole item in the session (the issue description, the email body).

Screenshots: save them into the screenshot folder (`screenshots_dir`, `screenshots/` by default) and leave them there. Never copy them into an entry yourself: the BM moves those the session took for the entry into `evidences/` on the entry's next document event. When the transcript does not say what a screenshot shows, say it in `facts`. QA screenshots are the exception: the QA skill files them.

## Protocol

A normal flow runs every phase in order: description, diagnosis, plan, implementation. Each phase needs its own go-ahead from the user; a combined request ("diagnose and fix it") starts only the first one.

- Present the diagnosis (root cause, evidence, severity) and let the user confirm or correct it. Only then submit `diagnosis-done`.
- Start planning (`planning-started`, plan mode) only when the user asks for it after that.
- Skip or merge phases only when the user says so for this entry.
- When planning starts for an entry before its plan, a hook reminds you of this.
- A diagnosis recorded before the user confirmed it: tell the user, submit `back-to-diagnosis`, and follow the protocol from there.

## QA in the plan

Before an entry's plan is approved, ask the user with AskUserQuestion which QA they want:

- `full`: the QA skill with its report, published as an artifact.
- `light`: the session runs the plan's cases (manual checks, logs) and the QA skill records them in `qa/results.json`, without a report.
- `none`: no QA; the plan says why.

The QA skill is `backoffice:qa-backend` when `home_platform` in `.claude/backoffice.json` is `backend`, else `backoffice:qa-frontend`. Design the plan's QA with it.

Then give the plan a `## QA` section: the type, when QA starts (for example after the last implementation commit, before the PR), and the cases: flow, platform, expected result, and who runs each (agent or user; in a backend repository also `frontend:<platform>`). For `none`, write `none: <why>` under the heading. A hook denies ExitPlanMode for an entry's plan without a QA heading.

When QA is due as the plan says: submit `implemented` if not done yet, then `qa-started`, then run the QA skill. With `none`: submit `qa-started`, and `merged` when the PR merges.

## Pull request

To open the PR, use the provider skill for the remote (`create-pr-bitbucket` for Bitbucket); it submits `pr-opened` itself. When a PR for the entry exists otherwise, submit `pr-opened`. The BM writes `pull-request.md`, the trace of the PR: its link, its current description and what the user wants kept with it. When the description changes or the user adds something to keep, submit `amend` with `docs: pull-request.md` and the new content in `facts`.

The backlog column `pr_status` (`draft`, `open`, `rc` for changes requested, `merged`, `declined`) is read from the PR host at session start and on `sync`; never set it. GitHub uses `gh`. Bitbucket needs `BITBUCKET_TOKEN` in the environment (with `BITBUCKET_USER`, the account email, for an Atlassian API token); without it, an attention line says the status was not read. A PR attention line is a reminder: `merged` stays your event, after QA.

## Events

| Event | When | Fields |
|---|---|---|
| `new` | A bug report arrives (email, Jira issue, user) and no entry exists. | `severity`; `report_date` if not today; `refs` for several references; `sources`; `facts` |
| `picked` | The user picks a `created` bug to work on. | — |
| `unpicked` | From `diagnosis` or `plan` back to `created`, on the user's word: the bug was picked but nobody worked on it yet, so it returns to the backlog. Documents and branch stay. | — |
| `diagnosis-done` | The user confirmed the diagnosis you presented (see Protocol). | `severity` (definitive); `facts` |
| `planning-started` | The user explicitly starts planning the fix, after `diagnosis-done`. A request that also asked for the diagnosis is not that start. | — |
| `plan-approved` | The user approves the plan (ExitPlanMode accepted). | `plan_file`; `platforms`; `branch` if it exists |
| `implementation-started` | The fix branch exists after the plan was approved without one. | `branch` |
| `plan-changed` | An approved plan changes (platform feedback, PR changes). | `plan_file`; `platforms` if they change; `facts` |
| `feedback-opened` / `feedback-settled` | The entry is blocked on another platform: a report or questions go to it or arrive from it (opened) / every awaited answer arrived (settled), including one the diagnosis waits on. Each round is recorded in `feedback/`. An answer that leaves the exchange open: `amend` naming its round document; an answer that starts a new round: `feedback-settled`, then `feedback-opened`. | `with` (the other platforms of the exchange); `sources` where the message or answer lives, if not in the session; `facts` |
| `tech-priority-set` / `tech-priority-cleared` | The technical team marks / unmarks the entry as technical priority, whatever its severity. | — |
| `implemented` | The implementation is complete, tested and committed. | `facts` (branch, commits, verification) |
| `pr-opened` | A pull request for the entry exists (draft or open), opened in the session or by the user. | `pr` (the PR URL); `facts` with the PR description when the session does not show it |
| `qa-started` | QA starts as the plan's QA section says, or a merged entry needs QA again after a late bug. Run the QA skill (see QA in the plan) with the plan's QA type. | — |
| `merged` / `reopened` / `deployed` | The PR is merged into the integration branch, after QA / from `qa` or `merged`; from `qa` only on the user's word, or for a finding that needs re-planning (then `plan-changed` with an annex) / the fix runs in production. | — |
| `back-to-diagnosis` | From `plan`, `implementation` or `qa`, on the user's word: the diagnosis was recorded before the user confirmed it, work started before the protocol, or a finding invalidates the diagnosis, not only the plan. The branch stays recorded. Then follow the protocol again: `diagnosis-done`, `plan-approved` (rewrites `plan.md`). | — |
| `closed` | The bug ends without a code change, from `created`, `diagnosis` or `plan`. | `reason`: `already-fixed`, `not-reproducible`, `duplicate` or `wont-fix`; `note` (e.g. the fixing commit or the duplicated entry) |
| `rename` | The entry gets a tracker reference. Allowed at any status, also while BM work is open. | `refs` |
| `reclassify` | A `created` bug turns out to be a proposal (the user's word, or their answer as at `new`). Only from `created`. The proposals agent rewrites `description.md` as for `new`. | `to: proposals`; `priority` only if the source states one; `facts` (why, e.g. the user's decision); `sources` |
| `amend` | Late facts or corrections for existing documents. | `docs` (file names); `facts` |

Severity: `critical` (a critical flow is blocked in production, e.g. payments, order creation), `high` (not directly blocking, but impacts persisted data), `medium` (no blocking or data impact, but the logic misbehaves), `low` (anything else). At `new`: the reported level, or a preliminary upward estimate. At `diagnosis-done`: the definitive level.

Fields: `platforms` are the other platforms the plan touches (the keys of `platforms` in `.claude/backoffice.json`); `sources` are files, tracker keys, email subject/sender/date or thread hints; `facts` hold only what the transcript cannot show (a decision taken outside the session, a PR state). They state facts, never how to write a document: the agents follow their templates (a reporter's cause or fix stays out of a bug's `description.md`). Before a substantial `amend` of a non-deliverable document (deployment plan, procedure), get the user's approval and say so in `facts`.

Sync: when the user asks to refresh the backlog, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bm.py" sync` and relay its changes and attention lines. Sync refreshes `pr_status`; it never sets `merged` or `deployed`: ask the user.

## Queue

The BM queue belongs to no session: an item keeps the conversation that submitted it, and any session's end of turn may launch it once that turn is over. Never edit `.backoffice/queue.json` or call `bmqueue`; the guard denies it. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bm.py" queue` lists open BM work and flags stuck items (startup and `sync` report them too). A stuck item is the user's call, never yours: tell the user, and only on their explicit order run `bm.py queue requeue <ids>` (dispatch again; with no source conversation the agent works from the facts only) or `bm.py queue drop <ids> --note "<why>"` (close without work). Both ask the user for approval.

## Agents

At the end of the turn a hook lists the agents to spawn; make exactly those calls. Never send a new event to a running agent: submit it.

A report line `Needs: <fact>` means the agent stopped on a gap. Ask the user with AskUserQuestion, then send the answer to the same agent with SendMessage, saying it is the user's decision. A later event does not answer it: the item stays open, and blocks `reclassify`, until that agent finishes. Relay each report in 1-3 lines: entry, what changed, any `source ...: differs`.
