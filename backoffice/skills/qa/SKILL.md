---
name: qa
description: Shared QA procedure for backoffice entries (bugs or proposals) - folder, statuses, QA types, scope, approval gate, execution, evidence, results, report and close. Loaded by qa-backend and qa-frontend; to run QA, use the one for the repository's `home_platform`.
user-invocable: false
---

# QA

The shared part of the QA of one or a few entries, from plan to report. `qa-backend` and `qa-frontend` add their own steps. You run it in the main session. There is no background agent. The result is `<entry>/qa/results.json`, evidence files and, for a full QA, `<entry>/qa_report.html`, published as an artifact.

Handoff events go through `bug-handoff` or `proposal-handoff`, by kind. Never edit `backlog.csv` or entry documents yourself.

## Folder

For a multi-entry run, everything lives in the first entry; `results.json` `entries` lists all.

```
<entry>/qa/results.json          plan and results (schema: assets/results.example.json)
<entry>/qa/<CASE-ID>/            evidence files and notes.md
<entry>/qa/_shared/test-data.md  data read live for the run
<entry>/qa/_scripts/             scripts the user runs on a server
<entry>/qa/_host/                their output, H<n>.log
<entry>/qa/_delegated/R<n>.md           request sent to a frontend session
<entry>/qa/_delegated/R<n>_report.md    its filled copy
<entry>/qa_report.html           generated; never edit by hand
```

## Statuses and ids

Case id: `<PLAT>-<GRP>-NN` with PLAT = `BE`, `AND`, `IOS`, `WEB`. Example: `AND-PAY-02`.

| Status | Meaning |
|---|---|
| `pass` | Expected result seen, with evidence. |
| `fail` | Expected result not met, whatever the cause. Put the cause in the note: this change, pre-existing, other platform, data. |
| `partial` | Part proven. Say which part. |
| `blocked` | Cannot run. Say what unblocks it. |
| `na` | Feature absent or case does not apply. |
| `not run` | Planned, not executed. |

`manual: true` marks a case the user verified without recorded evidence.

## QA type

The plan's QA section (`Verificación` › `QA` in `plan.md`) sets the type, when QA starts and the first cases. A plan without one: ask the user for the type.

- `full`: the whole procedure.
- `light`: the cases are the plan's, approved with it. Do Scope, write the cases into `results.json` as `not run` (no Explore mapping, no test-data file, no report, no approval), run Setup, Execute, Evidence and Record as needed, and report as in step 3 of Report, without a link. No `qa_report.html` and no artifact unless the user asks for the report.
- `none`: nothing to run. Tell the user, and submit `merged` when the PR merges.

## Scope

1. Read each entry: description, diagnosis or analysis, `plan.md`, platform plans, annexes, reports.
2. Read the branch diff against the integration branch and the PR state.
3. Read the project QA conventions (CLAUDE.md, rules, knowledge docs). Ask once for what is missing: environment, store and account rules, payment permission, split between user and agent.
4. The user states a lasting rule? Offer to add it to the project conventions. Never save session-only limits (for example hardware) as memory.
5. Submit `qa-started` per entry (from `implementation`, or from `merged` for a late bug).

## Plan (approval gate)

Read the reference of each platform in the run before you plan.

1. Use an Explore subagent to map the changed flows with file:line facts.
2. Start from the plan's QA cases, then add cases for the home platform and each platform in the entry's `platforms`. Group by area. Fields: refs, priority, preconditions, steps, expected.
   - P0: the change itself, money, data. P1: other changed behavior. P2: smoke.
   - Add regression smoke on the touched flows.
   - List known issues so nobody reports them as regressions.
   - Skip what other platforms' results already proved.
3. Triage blockers: tag cases that need the user or another team (admin edits, card entry, camera, server scripts, fixtures).
4. Read test data live (API, read-only DB) into `qa/_shared/test-data.md`. Never write passwords.
5. Write `results.json` with every case `not run`, run `qa-report`, and get approval (plan mode or AskUserQuestion) before you execute.

## Setup

1. Check the environment read-only: deployed commit equals branch head, migrations applied.
2. Health-check critical dependencies first (for example payments). Gate the cases that depend on them.

## Execute

- Run the cases that need no user action first.
- Batch the user's actions into one numbered to-do list with exact steps. Blocked on the user: stop and save the results.
- Workers are subagents (sonnet, effort medium; Explore with haiku), one phase per worker. The brief holds the cases, this skill's rules, the platform reference, the test-data path, and a one-line report format. Pass credentials by reference, never in a brief.
- Give status updates unprompted. Detect a stalled worker and report it.
- Verify worker claims before you record them. Example: before you blame the backend, repeat the request clean, without cookies.
- Shared environment: do only what the user allowed (test accounts, test-card payments). Never production. Personal accounts are read-only.
- Verify every admin or fixture change through the API before you test on it.
- Record the data you create (orders, accounts, fixtures) in `data_created`. Clean up only on request.

## Evidence

- Put files in `qa/<CASE-ID>/`, named `NN-<kebab-description>[-<key value>].<ext>`: `.png`, `.jpg`, `.http`, trimmed `.json` XHR, `.sql.tsv`, `logcat-<case>.log`.
- Screenshot tools save into the screenshot folder (`screenshots_dir`). Move each QA screenshot from there into its `qa/<CASE-ID>/` under the name above, at once, so no BM files it into `evidences/`.
- Write a `notes.md` per case: date, environment, data ids, steps with evidence refs, observed vs expected.
- New round: append `## Round N` to `notes.md` and prefix new files `rN-`. Never delete earlier evidence.
- Mask tokens, Authorization headers, cookies, secrets, passwords, checkout session ids and personal data. Grep `qa/` for secrets before you publish.

## Record

- Update `results.json` after each phase: status, note, `fail` box (expected, observed, cause, impact) for failures.
- Note substitutions (for example a different product when the planned one is missing).
- Number the findings. Each has file:line, evidence, scope.
- Bug outside the entry: ask the user, then use handoff `new`.
- Finding in the change that needs re-planning: tell the user. On their word, submit `reopened`, then `plan-changed` with an annex.
- Questions for other platforms go in `other_platforms`; record their answers there.

## Report

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bm.py" qa-report <entry>`. It validates `results.json` and writes `qa_report.html`. A `refused:` line names the bad field.
2. Publish `<entry>/qa_report.html` with the Artifact tool. First time: store the returned `artifact_url` in `results.json`, then run `qa-report` again so the file carries it. Later rounds: republish to that URL.
3. Tell the user the counts, the verdict, the link and the open items.

## Close

1. Stop the emulators the run started. Ask the user about saving the trace (adbmm `trace_save`).
2. The entry stays in `qa`. Submit `merged` only when the PR merges. A `sync` line `merged into <integration> while in QA` is a reminder, not the event.
3. Failures stay in QA. Submit `reopened` only on the user's word, or for a finding that needs re-planning.
