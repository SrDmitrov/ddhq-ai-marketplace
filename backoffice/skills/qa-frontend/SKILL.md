---
name: qa-frontend
description: QA of a frontend repository's own backoffice entries (bugs or proposals), where `home_platform` in `.claude/backoffice.json` is not `backend` (Android, iOS, web), in the main session. Use when the user asks for QA, to test the flows of an entry, to build or run a QA plan, to re-test a merged entry after a late bug, to record a light QA the plan defines, when planning starts for an entry, or when a backoffice nudge or sync line says an entry needs QA. Not for a message that starts with `QA REQUEST` (qa-frontend-delegated).
---

# QA, frontend

Load `backoffice:qa` and follow it: Scope, Plan (approval gate), Setup, Execute, Evidence, Record, Report, Close. This skill adds what a frontend run needs.

At planning, only design the plan's `## QA` cases, as the handoff skill says. Nothing runs until QA is due.

## Rules

- Fix no code during QA.
- Setup, between the environment check and the health check: build and install. Start devices or the browser per the platform reference.
- Run one emulator or browser flow at a time unless the user allows more.

## Platforms

- Android: `${CLAUDE_PLUGIN_ROOT}/skills/qa/references/android.md`
- Web: `${CLAUDE_PLUGIN_ROOT}/skills/qa/references/web.md`
- Backend cases: `${CLAUDE_PLUGIN_ROOT}/skills/qa/references/backend.md`
- iOS: the plugin has no automation for it. Put its cases in the report as a manual checklist and give it to the user. Set `manual: true` and the status once the user verifies each case.
