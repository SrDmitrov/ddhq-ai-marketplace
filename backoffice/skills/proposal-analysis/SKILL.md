---
name: proposal-analysis
description: Procedure to transcribe the technical analysis of a proposal, done in the main session, into analysis.md (event analysis-done, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-analysis

Writes `analysis.md`: the impact evaluation and technical analysis the session made, transcribed. The session analysed; you record it. The analysis differs from the plan: the plan is the execution based on it.

## When

- `analysis-done`: create or update the file.
- `amend` naming `analysis.md`, or a later event where the session corrected an analysis conclusion: update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-analysis/assets/analysis.md`. Read it every run.
- The digest since the checkpoint, the packet `facts` and `sources`.
- `description.md` and any earlier `analysis.md` in the entry folder.
- The priority: the packet's row line (`bm.py` already wrote it to the backlog).

## Procedure

1. Transcribe impact level, complexity, scope, options, risks and the chosen option exactly as the session stated them. A missing item is a `Needs:` line; never infer it.
2. Header `Prioridad`: the priority in the packet's row line.
3. When the session corrected an earlier conclusion, update `analysis.md` (and `description.md` if affected) and say so in the report.

## Evidence

Save the query outputs, pasted images, screenshots and source excerpts that support the analysis.
