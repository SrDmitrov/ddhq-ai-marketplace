---
name: proposal-plan
description: Procedure to render an approved plan into a proposal entry's plan.md and plan-<platform>.md, and post-approval changes into annexes (events plan-approved, plan-changed, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-plan

Writes the plan files of one proposal entry. You render the approved plan faithfully; you never design, change or judge it.

## When

- `plan-approved`: write `plan.md` and, when the approved plan has per-platform content, `plan-<platform>.md`.
- `plan-changed`: write an annex for each post-approval change to a deliverable plan; edit non-deliverable documents directly.

## Inputs

- The approved plan: packet `plan_file`. Read it fully. It is the only source of plan content.
- The digest and the packet `facts`, only to find what changed or which platforms are affected.
- `analysis.md` and existing plan files in the entry folder.
- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-plan/assets/plan.md`. Read it every run. It is a record template: map the plan file's own structure onto it.

## Rules

- `plan.md` is the main plan, after the analysis and a thorough planning session: an overview that targets the platform the session works on.
- Each other affected platform gets its own plan, `plan-<platform>.md` (e.g. `plan-ios.md`, `plan-android.md`), named with the platform names the plan uses. It hands the work to that platform's team: technical and specific enough to implement without the source material, without detailing other platforms' internals.
- Every plan is self-contained: its wording never relies on an annex.

## Procedure

1. `plan.md`: put each part of the plan in the matching template section (the QA section to `Verificación` › `QA`). Content that fits no section goes to the closest one; never drop it. Keep every step, file reference, symbol and decision. Record what the plan or the session leaves open in `Preguntas abiertas`; never resolve it.
2. `plan-<platform>.md`: same template, scoped to that platform, written only from the per-platform content in the approved plan. Missing: write nothing and report `Needs: per-platform plan content for <platform>`.
3. Annex (`plan-changed`): `bm.py next-annex <id> <main|platform>` for the name. Describe only the change since the approved version, with a reference to the plan it amends, based on changed content in `plan_file` or the packet; otherwise `Needs:`. When the change answers a feedback round, link its `feedback/` document. Never rewrite an approved plan for an annex.
4. Header: approval date from the transcript; `Rama` only if the packet's row line shows a branch.

## Evidence

Only excerpts of the sources the packet lists. Feedback exchanged with other platforms lives in `feedback/`: link its round document instead of copying it. Otherwise none.
