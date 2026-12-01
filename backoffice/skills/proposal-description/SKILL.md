---
name: proposal-description
description: Procedure to create or update a proposal entry's description.md (event new, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-description

Writes `description.md`: what is asked and by whom, before any evaluation.

## When

- `new`: create the file (`bm.py` already created the folder).
- `amend` naming `description.md`, or a later event that adds or corrects description facts (sources, a priority the source states): update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-description/assets/description.md`. Read it every run.
- The digest, the packet `facts` and `sources`. Read local files in `sources` fully.
- Existing files in the entry folder.

## Procedure

1. Fill the template: what is asked, its origin, the priority only if the source states it, the referenced material. Describe only: no evaluation, no analysis, no plan.
2. Never invent. A missing fact goes in `Información faltante / inconsistencias`; a fact the document cannot do without is also a `Needs:` line.
3. A source that differs from the main session's paraphrase: state both versions in the file only if the session did; otherwise report the difference.

## Evidence

Save the source excerpts (Jira, email) and the screenshots or files that define the request. Link each from `Material de referencia`.
