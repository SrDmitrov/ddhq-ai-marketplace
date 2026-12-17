---
name: jira-ticket
description: Writes the Jira ticket description of a backoffice entry (bug or proposal) in the main session and saves it as jira-ticket.md in the entry folder. Use when the user asks to draft, write or prepare a Jira ticket, ticket description or issue text for a bug or proposal entry, or for every entry without a Jira reference. Main session only; subagents must not invoke it.
---

# Jira ticket description

Main session only. Writes `<entry>/jira-ticket.md`, ready to paste into Jira. It never creates or edits
Jira issues and never touches `description.md`, `backlog.csv` or other backoffice files.

Paths and names come from `.claude/backoffice.json`: entry folders live under `<docs_root>/<folders.bugs>/`
and `<docs_root>/<folders.proposals>/`; an entry without a tracker reference starts with `<tracker.none>_`.

## Input

- One entry folder (e.g. `docs/bugs/no_jira_wrong-credentials-generic-error`), or
- "all without Jira": every entry folder of both kinds whose name starts with `<tracker.none>_`.

## Procedure

1. **Find the Jira project.** Use the project key from the project's CLAUDE.md or from tracker references
   already in the backlogs. If neither gives one, ask the user. Pick the Atlassian MCP server by the
   user's rules; if they give none, ask.
2. **Check Jira first.** Search the project (`searchJiraIssuesUsingJql`) by key terms of the entry. If a
   ticket already covers it, do not write the file: report the entry and the matching key.
3. **Read the entry**: `description.md`, then `diagnosis.md` or `analysis.md`, `plan.md` and `evidences/`
   notes if they exist.
4. **Verify in code.** Every `path:line` in «Causa» must be checked in the current code (Read/Grep).
   With no diagnosis, trace the cause yourself, scoped to the flow in the description. If the cause
   cannot be confirmed, write `Pendiente de diagnóstico.` and list only what was confirmed.
5. **Write** `jira-ticket.md` from the template (see «Template»). Overwrite only if the user asks.
6. **Report** the path, the proposed title and anything left unconfirmed.

## Template

Copy [assets/jira-ticket.md](assets/jira-ticket.md) and fill every placeholder: title line first, then
the description. Bugs keep «Pasos para reproducir»; tasks and proposals rename it to «Situación actual»
and end the steps with a `Resultado: …` line.

## Rules

- Write in the configured `language` (the template is Spanish). UI texts and screen names go in «».
  Code, paths and identifiers go in backticks.
- Title: the symptom the customer sees, not the cause. Prefix `[<Platform>]`: `home_platform` from the
  config, or the platform that must change.
- «Causa»: full repo paths from the repository root, with line numbers, ordered from screen to data layer.
- Test criterion: use the real test class (existing or the one the fix would add). If the fix cannot be
  unit-tested, use a manual check instead (e.g. «Revisión manual con TalkBack de …»).
- Facts only from the entry and the code. Mark estimates as such; never invent reproduction results.
- Drop secrets and personal data (addresses, phones, emails, passwords) from steps and evidence quotes.
- If the fix belongs to another platform (e.g. backend), say so in «Descripción» as a dependency and keep
  the home platform's part, if any, as the ticket scope.
- «Esfuerzo estimado» is mandatory: give a rough figure in hours from the solution scope.
