---
name: backend-estimate
description: Estimates backend development effort (person-hours, T-shirt size, min–max ranges) for Jira tickets, bugs, proposals or plans, by delegating to an estimator subagent with ddhq's anchored backend scale. Use whenever the user asks to estimate, size or quote effort, story points or t-shirt sizes for backend work (endpoints, APIs, services, migrations, integrations), or asks how many hours or days a backend ticket or bug will take, even if they do not say "estimate". Not for runtime, build or query durations.
---

# Backend estimate

Domain: **backend**. Anchor: M (~8h) = a GET endpoint end to end, without tests.

Files:

- `${CLAUDE_SKILL_DIR}/../../references/run.md` — the steps. Read it fully and follow it.
- `${CLAUDE_SKILL_DIR}/../../references/method.md` — the method, passed to the estimator.
- `${CLAUDE_SKILL_DIR}/../../references/backend.md` — the domain reference, passed to the estimator.

When a request mixes backend and frontend work, estimate the backend part here and say that the
frontend part needs the `frontend-estimate` skill.
