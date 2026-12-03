---
name: bug-diagnosis
description: Procedure to write or update a bug entry's diagnosis.md from the session's findings (event diagnosis-done, or amend). Used only by the backoffice-manager-bugs agent; the main session must not invoke it.
user-invocable: false
---

# bug-diagnosis

Writes `diagnosis.md`: the diagnosis the session established, transcribed. The session diagnosed; you record it.

## When

- `diagnosis-done`: create or update the file.
- `amend` naming `diagnosis.md`, or a later event where the session refined or corrected the diagnosis: update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/bug-diagnosis/assets/diagnosis.md`. Read it every run.
- The digest since the checkpoint, the packet `facts` and `sources`.
- `description.md` and any earlier `diagnosis.md` in the entry folder.
- The definitive severity: the packet row line (`bm.py` already wrote it to the backlog).

## Procedure

1. Transcribe findings, reproduction steps, code references, query results, root cause, impact and confidence exactly as the session stated them. Add no conclusion, cause or fix the session did not state.
2. Header `Severidad definitiva`: the severity in the packet's row line.
3. If the diagnosis contradicts `description.md`, leave `description.md` as it is unless the session corrected it; report the difference.
4. Several sessions can extend one diagnosis: add dated sections (`## Revisión YYYY-MM-DD`) instead of rewriting earlier findings, unless the session corrected them.

## Evidence

Save the query outputs, logs, screenshots and source excerpts that support the root cause.
