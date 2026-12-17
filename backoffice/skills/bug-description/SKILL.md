---
name: bug-description
description: Procedure to create or update a bug entry's description.md (event new, reclassify, or amend). Used only by the backoffice-manager-bugs agent; the main session must not invoke it.
user-invocable: false
---

# bug-description

Writes `description.md`: the reporter's view of the bug, before any diagnosis.

## When

- `new`: create the file (`bm.py` already created the folder).
- `reclassify`: the entry came from the proposals with their `description.md`. Rewrite it in this template as for `new`.
- `amend` naming `description.md`, or a later event that brings new facts about the original report: update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/bug-description/assets/description.md`. Read it every run.
- The digest, the packet `facts` and `sources`. Read local files in `sources` fully.
- Existing files in the entry folder.

## Procedure

1. Fill the template with what the report and the sources say: what happens, examples, the impact the reporter states, the reported severity. The description is the reporter's view: no causes, no fixes.
2. Severity: the one the source states; if none, the preliminary upward estimate the main session gave in the packet. Mark an estimate as such.
3. `reclassify`: the old `description.md`, its evidences and the packet are the sources. Keep every fact and evidence link; fill `Reclasificación` from the packet `facts`.
4. `TL;DR`: a 30-45 second pitch of the entry for anyone on the team (PM, client, developer). 2-4 short sentences: what fails, who it hits, why it matters. Plain words, slightly technical: keep only the technical term the reader needs. Write it last, from the filled sections; it adds no fact of its own. Rewrite it whenever the description changes.
5. Never invent. A missing fact goes in `Información faltante / inconsistencias`; a fact the document cannot do without is also a `Needs:` line.

## Evidence

Save the source excerpts (Jira text, email body) and the screenshots, logs or query outputs that show the bug. Link each from `Evidencias y material de referencia`.
