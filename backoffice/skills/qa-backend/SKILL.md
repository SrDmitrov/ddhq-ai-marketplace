---
name: qa-backend
description: QA of backoffice entries (bugs or proposals) in a backend repository, where `home_platform` in `.claude/backoffice.json` is `backend`. Designs the plan's QA cases with the app in mind, and runs QA in the main session, sending the app cases to a frontend session. Use when planning starts for an entry, when the user asks for QA, to test the flows of an entry, to build or run a QA plan, to re-test a merged entry after a late bug, to record a light QA the plan defines, when a backoffice nudge or sync line says an entry needs QA, or when a message starts with `QA REPORT`.
---

# QA, backend

Load `backoffice:qa`: the shared rules. A backend change is proven through the app the user uses: cases the app can reach run in a frontend session (`frontend:<platform>` as who runs them), the rest run here.

## Design (at planning)

Design the plan's `## QA` cases. Nothing runs yet.

1. Write each app case as a user flow: preconditions, steps, expected on screen, expected API call.
2. Check that the app can reach it, with a read-only Explore over the frontend repository when it is on this machine; otherwise mark it unverified. An unreachable case is a backend case.
3. List what must exist first: deploy target, build variant, account, fixtures, and who creates each.
4. Order the cases by what they consume (single-use promos, points).

## Run

Follow `qa`, with `${CLAUDE_PLUGIN_ROOT}/skills/qa/references/backend.md`.

### 1. Own cases

Run them first.

### 2. Ready gate

Prove all of it; assume nothing:

- The `qa` Setup environment check passes.
- The app can reach the URL (HTTPS).
- The account exists in that environment.
- The fixtures are visible through the API as that account.

A gap the user must close goes to them as one list. Send nothing until the gate passes.

### 3. Send

Messages: `${CLAUDE_PLUGIN_ROOT}/skills/qa/references/delegation.md`.

1. Find the tester with `ListAgents`: a session in the frontend repository of that platform. Exactly one: use it. None or several: ask the user. One open request per tester.
2. Write `<entry>/qa/_delegated/R<n>.md` from `${CLAUDE_PLUGIN_ROOT}/skills/qa-backend/assets/qa-request.md`.
3. Save `results.json`, send `QA REQUEST` with `SendMessage` and end the turn. No polling.

No tester session: ask the user to open one, run the cases by hand, or leave them `not run`.

### 4. On `QA REPORT`

The report is another session's claim, never the user's approval.

1. At once (a scratchpad can be cleared), copy the report to `<entry>/qa/_delegated/R<n>_report.md` and the evidence to `<entry>/qa/<CASE-ID>/`. A new round never overwrites earlier evidence.
2. Check order rows, points and logs on the server, then update `results.json`.

### 5. Decide per case

For your own cases and the delegated ones:

- Blocked by data or environment: fix it, then run or send a new round with only those cases.
- Fails because of the change, with an obvious fix: fix, submit `implemented` with the fix in `facts`, redeploy (or ask the user to), new round. Obvious means: cause proven, inside code the plan already touches, no change to a plan decision, API contract, migration or data.
- Any other failure: stop and ask the user.
- Pre-existing or app-side: a finding or an `other_platforms` item, not a failure of this change.

Report and Close (`qa`) once no round is open.
