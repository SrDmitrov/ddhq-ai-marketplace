---
name: bug-solution-report
description: Procedure to write or update a bug entry's solution_report.md after implementation (event implemented, or amend). Used only by the backoffice-manager-bugs agent; the main session must not invoke it.
user-invocable: false
---

# bug-solution-report

Writes `solution_report.md`: what was implemented and verified, transcribed. You never judge the result.

## When

- `implemented`: create or update the file.
- `amend` naming `solution_report.md`, or a later event where the session adjusted the implementation or its results: update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/bug-solution-report/assets/solution_report.md`. Read it every run.
- The digest since the checkpoint, the packet `facts` (branch, commits, verification results) and `sources`.
- `description.md`, `diagnosis.md`, `plan.md`, platform plans and annexes in the entry folder.

## Procedure

1. Fill each template section from the entry files and the session. Sections that summarize earlier files reference them (`description.md`, `diagnosis.md`, `plan.md`) instead of copying them.
2. `Desviaciones respecto al plan`: only deviations the session, the annexes or the commits show, each with its reference. None shown: say so in one line; never infer one.
3. `Resultados y conclusiones`: only results the session shows, with evidence references, and the scenario (solved, partial, unsolved) the session established. Unclear: `Needs:`.
4. Never invent test results, commits or branches.

## Evidence

Save the verification outputs from the session (query outputs, logs, test runs, screenshots of UI checks) and source excerpts.
