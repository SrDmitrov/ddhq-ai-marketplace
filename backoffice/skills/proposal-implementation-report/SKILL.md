---
name: proposal-implementation-report
description: Procedure to write or update a proposal entry's implementation_report.md after implementation (event implemented, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-implementation-report

Writes `implementation_report.md`: what was implemented, the adjustments made and what remains for other platforms, transcribed.

## When

- `implemented`: create or update the file.
- `amend` naming `implementation_report.md`, or a later event where the session adds adjustments or corrects earlier statements: update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-implementation-report/assets/implementation_report.md`. Read it every run and follow its sections and scenarios.
- The digest since the checkpoint, the packet `facts` (adjustments, pending actions on other platforms) and `sources`.
- `description.md`, `analysis.md` and `plan*.md` in the entry folder.

## Procedure

1. Fill each template section. Summaries reference the detailed files instead of copying them.
2. Transcribe what the session says was implemented, the adjustments versus the plan, and what remains for other platforms or third parties. Never invent; a missing fact is a `Needs:` line.
3. Pick the template scenario (complete, or pending other platforms) from the session; unclear: `Needs:`. Avoid unjustified absolute claims.

## Evidence

Save the verification outputs from the session (query outputs, logs, test runs, screenshots of UI checks) and source excerpts.
