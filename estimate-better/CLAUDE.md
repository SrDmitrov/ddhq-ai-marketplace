# estimate-better

Development rules and design decisions for this plugin. Usage is in `README.md`.

## Layout

- `references/method.md`: the generic estimation method (reading, breakdown, ranges, uncertainty,
  scope, overlap, output). The same for every domain.
- `references/<domain>.md`: one domain's anchor, size scale, done boundary and domain-specific
  adjustments (backend: an endpoint; frontend: a screen or a multi-screen flow).
- `references/run.md`: the steps every domain skill follows (gather input, resolve the anchor,
  delegate, report).
- `skills/<domain>-estimate/SKILL.md`: a thin entry point per domain. It names its domain reference
  and follows `run.md`. A new domain adds a reference file and a thin skill, never a copy of the method.
- `agents/estimator.md`: the Opus subagent that does the estimate in a fresh context, explores by
  itself and reports back. It cannot ask the user; it returns `NEEDS INPUT` instead, and the skill asks.

Skills reach the shared files through `${CLAUDE_SKILL_DIR}/../../references/` and pass absolute paths
to the estimator.

## Design decisions

- Effort is pure human effort. AI assistance is deliberately not counted: it would shorten the time,
  not the effort.
- The plugin estimates effort (person-hours), not duration or delivery dates. Waiting time is excluded.
- Ranges (min–max), never single points. The ends are optimistic and pessimistic scenarios, not
  probabilities.
- Every adjustment names its condition. No unexplained buffers.
- Tests are a separate work item, about +30% of the implementation.
- Backend: M (~8h) = a GET endpoint end to end without tests, including frontend validation; a write
  endpoint is 16–24h; a degraded architecture raises min by 25% and max by 30%.
- Source for the method: Adnan Masood, "How to estimate software: the economics of code, part 1".

## Open questions

- Is code review inside each size or a separate item like tests?
- Validation of estimates: a per-project log of estimated versus actual hours to calibrate the scales?
- Frontend anchor and scale (`references/frontend.md` is a draft).
