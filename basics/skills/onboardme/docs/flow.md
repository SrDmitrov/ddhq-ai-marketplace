# onboardme flow

Maintenance doc, not loaded by the skill. Flow as of 0.18.6 (`babad1a`). Since 0.18.7, step 1a stops until `git fetch` succeeds, and Extend without paths offers the parent-listing and additional-working-directory candidates as options.

```text
┌─────────────────────────────────────────────────────────────┐
│                /onboardme   (replaces /init)                │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 1a. SYNC TO LATEST CODE                                     │
│ git fetch  (mandatory; fails in sandbox -> user runs        │
│            ! git fetch)                                     │
│ git status -sb + git log -1                                 │
│ not develop or behind? -> AskUserQuestion:                  │
│   switch + pull  |  document checkout as is                 │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 1b. SIBLINGS   ls parent dir (names only, no reading)       │
│ AskUserQuestion, always, even if listing looks empty        │
└──────────────────────────────┬──────────────────────────────┘
              ┌────────────────┴────────────────┐
              │                                 │
┌─────────────▼─────────────┐     ┌─────────────▼─────────────┐
│ ISOLATE                   │     │ EXTEND                    │
│ this repo only,           │     │ found + user paths;       │
│ never mention             │     │ read their CLAUDE.md      │
│ siblings                  │     │ + docs/knowledge;         │
│                           │     │ their rules = leads       │
└─────────────┬─────────────┘     └─────────────┬─────────────┘
              └────────────────┬────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 1c. SURVEY   Explore subagents in parallel                  │
│ (model haiku, effort medium), path:line conclusions         │
└──────────────────────────────┬──────────────────────────────┘
         ┌─────────────────────┼─────────────────────┐
┌────────▼────────┐   ┌────────▼────────┐   ┌────────▼────────┐
│ Stack & build   │   │ Structure       │   │ Integrations    │
│ versions,       │   │ modules,        │   │ & envs: config, │
│ deprecated deps │   │ pattern, entry  │   │ CI, deploy,     │
│                 │   │ points, routing │   │ commands        │
└────────┬────────┘   └────────┬────────┘   └────────┬────────┘
         └─────────────────────┬─────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ + read .claude/rules/, global + parent CLAUDE.md            │
│ + confirm every subagent path:line with grep -n / sed -n    │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 2. INVENTORY EXISTING CONTEXT                               │
│ CLAUDE.md, AGENTS.md, .cursorrules, docs/, README, wiki     │
│ each claim -> keep | fix | drop | ask                       │
│ sources (README, module docs) are never edited              │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 3. PLAN & CONFIRM                                           │
│ check placement: ls -l docs/, git check-ignore, ls-files    │
│ print: knowledge files (+ offer known-issues.md),           │
│        keep/fix/drop table, IMPORTANT NOTES + sources       │
│ same turn -> AskUserQuestion (<=4 per call, chained):       │
│   approve plan | known-issues? | ask claims | placement     │
│   NOTES: multi-select, one option per bullet                │
│ rules: unbacked rule = question, not bullet                 │
│        script/config answers it -> state, don't ask         │
│        'not sure' -> leave out, report with command         │
│ material change -> show + ask again (loop)                  │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 4. WRITE docs/knowledge/*.md   (one topic, rule first)      │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 5. WRITE CLAUDE.md   (index, <=70 lines, approved NOTES)    │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 6. SELF-CHECK   writing-guide checklist, real lookups       │
│ failure -> fix -> re-check                                  │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│ 7. REPORT   branch+commit, files, fixed/dropped,            │
│ unverified + ! commands, security, debt, open questions     │
│ NO COMMIT: user reviews first                               │
└─────────────────────────────────────────────────────────────┘
```

The user is asked at three points:

- **1a:** if the checkout is not on `develop` or is behind its upstream.
- **1b:** isolate the repo or extend to its siblings. This is always asked.
- **3:** approval of the plan and of each IMPORTANT NOTES bullet.
