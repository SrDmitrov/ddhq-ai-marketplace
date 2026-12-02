# Estimation method

The generic method, the same for every domain. The domain reference (`backend.md`, `frontend.md`, …)
supplies the anchor, the size scale and the domain-specific adjustments.

Give every estimate the same shape: anchored sizes, ranges instead of points, a stated scope and the
reasons it could be wrong. An estimate earns trust when another person can inspect what was
estimated, how, and what would change the answer. A bare number from a model is not evidence, so
always show where it came from.

## What is estimated

- **Effort** in person-hours, not duration or a delivery date. Waiting time (review queues, QA
  turnaround, other teams, release windows) is outside the number.
- **Pure human effort.** AI assistance is deliberately not counted: it would shorten the time, not
  the effort.

## 1. Read what is already known

Read the existing analysis before sizing anything: the ticket (description, comments), its
diagnosis, plan or proposal docs, the related knowledge files, and the code the change would touch.
Fetch Jira tickets with the Atlassian MCP that matches the ticket URL; when none is available, report
that the ticket text is needed.

If only a title exists, estimate the investigation only and flag "sized from title".

Note for each ticket: confirmed root cause or not, pending decisions, data or migration work, client
compatibility constraints (e.g. no app release possible), external dependencies, and shared code,
branches or causes with the other tickets in the request.

## 2. Break down and size

Split each ticket into work items a developer would recognise. For each item, take an optimistic and
a pessimistic value from the domain scale; they become the ticket's min and max after summing. A
single point hides the uncertainty the reader needs to plan around, so always give min–max.

Match the detail to the decision: a small, well-understood bug gets one item and a size; spend the
breakdown on unfamiliar or large work. Do not refine 6h versus 8h.

Tests are a separate item: about +30% of the implementation hours, unless the domain reference says
otherwise.

The ticket's size is the class whose range holds the midpoint of its min–max. A ticket above the
largest size is under-analysed: split it, or estimate the investigation only and say so.

## 3. Adjust for uncertainty

Apply only the conditions that hold, and name each one in the risk notes. A buffer without a named
condition is not allowed: it hides the risk instead of showing it.

| Condition | Item to add | Max widening |
|-----------|-------------|--------------|
| Root cause not confirmed | Investigation (S) | +50% |
| Decision pending (product, client, architecture); name it | none | +25% |
| Unfamiliar code or module | Investigation (S–M) | none |
| External dependency (third-party API, another team) | none | +25%; waiting time is excluded |

The domain reference adds its own conditions and multipliers.

Arithmetic, in this order:

1. Add the items to the breakdown and sum min and max.
2. Apply the domain multipliers (they raise min and max).
3. Add up the max widenings that apply (they do not compound), cap the sum at +100%, and apply it
   once to the max.
4. Round to whole hours.

## 4. Fix the scope

State the **done boundary**: where the counted work stops. The domain reference sets the default.

Mark each checklist line included or excluded:

- Implementation
- Investigation or reproduction
- Migrations
- Tests
- Code review and fixes from review
- Data fixes on production
- QA (manual or on device)
- Documentation
- Deployment or release coordination

Default: implementation, investigation, migrations and tests are included; the rest is excluded unless
the request or the project override says otherwise. List every exclusion in the output.

## 5. Apply overlap

When tickets share a branch, a root cause, a migration or a component, count the shared work once, on
one named ticket, so the saving is not claimed twice:

- Same branch: one setup, one review round, one deploy; about 1–2h saved per extra ticket.
- Same root cause: the fix counts once.
- Same migration: counts once.

Rows keep their standalone ranges; overlap is subtracted from the total only. Overlap also correlates
risk: tickets that share a cause share their pessimistic case, so say so in the notes.

## 6. Output

```
| Ticket | Scope | Size | Range |
|--------|-------|------|-------|
| ABC-1  | <one line> | M | 6–12h |
| ...    | ...   | ...  | ...   |
| **Total** | | | **min–max h** (after overlap) |
```

Then the basis of the estimate, one line each:

- **Anchor:** the one used, and its source (user, project override, default).
- **Done boundary:** where the counted work stops.
- **Excluded:** the checklist lines left out, plus waiting time.
- **Overlap:** tickets, what is shared, which ticket carries it, hours saved.
- **Risks:** each named condition or multiplier that changed a range, with its evidence.
- **Would change this estimate:** the assumptions that, if wrong, move the number most.

Rules:

- Min and max are optimistic and pessimistic scenarios, not guaranteed bounds or confidence levels.
  Never label them P10/P90 or percentages.
- The total is a rough envelope, not the sum of independent risks.
- Whole hours only.
- Single ticket: drop the Total row and the overlap note.
- Add the per-item breakdown when the request has 3 tickets or fewer.
- Days: convert at 8 effort hours per day (or the override's value), show hours beside them, and say
  they are effort days, not calendar days.
- Story points: they are team-relative, and a fixed hours-to-points rate changes their meaning. Use
  the team's own point scale from the project override; without one, give hours and say why.
