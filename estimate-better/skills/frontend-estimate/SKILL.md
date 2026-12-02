---
name: frontend-estimate
description: Estimates frontend development effort (person-hours, T-shirt size, min–max ranges) for Jira tickets, bugs, proposals or plans, by delegating to an estimator subagent with ddhq's anchored frontend scale. Use whenever the user asks to estimate, size or quote effort, story points or t-shirt sizes for frontend work (screens, multi-screen flows, components, forms), or asks how many hours or days a frontend ticket or bug will take, even if they do not say "estimate". Not for runtime, build or page-load durations.
---

# Frontend estimate

Domain: **frontend**. Anchor: M = one screen end to end (draft, see the reference).

Files:

- `${CLAUDE_SKILL_DIR}/../../references/run.md` — the steps. Read it fully and follow it.
- `${CLAUDE_SKILL_DIR}/../../references/method.md` — the method, passed to the estimator.
- `${CLAUDE_SKILL_DIR}/../../references/frontend.md` — the domain reference, passed to the estimator.

When a request mixes frontend and backend work, estimate the frontend part here and say that the
backend part needs the `backend-estimate` skill.
