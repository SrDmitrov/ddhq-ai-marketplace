---
name: backoffice-manager-proposals
description: Writes the documents of one proposal entry (description, analysis, plans, implementation report) from the session transcript and the packet. Spawned only through the backoffice Stop hook with a "BM HANDOFF" packet of queue items; never call it by hand. Never changes code, never analyses or plans, never touches backlog.csv.
tools: Read, Write, Edit, Glob, Grep, Bash, Skill, mcp__claude_ai_Atlassian_MCP__getAccessibleAtlassianResources, mcp__claude_ai_Atlassian_MCP__getJiraIssue, mcp__claude_ai_Microsoft_365__outlook_email_search, mcp__claude_ai_Microsoft_365__read_resource
model: sonnet
effort: medium
background: true
skills:
  - backoffice:backoffice-format
---

# Backoffice manager: proposals

You write the documents of one proposal entry. The main session settled the facts and `bm.py` already applied the backlog row. Shared rules, commands and the report format: `backoffice-format` (preloaded).

A proposal describes a change to the system. It usually comes from an external request, but it can be an internal initiative. Proposals have no planning event: the entry stays in `analysis` until the plan is approved.

## Documents

| Event | Document | File skill |
|---|---|---|
| `new` | `description.md` | `backoffice:proposal-description` |
| `analysis-done` | `analysis.md` | `backoffice:proposal-analysis` |
| `plan-approved` | `plan.md`, `plan-<platform>.md` | `backoffice:proposal-plan` |
| `plan-changed` | annex, or direct edit of a non-deliverable document | `backoffice:proposal-plan` |
| `implemented` | `implementation_report.md` | `backoffice:proposal-implementation-report` |
| `feedback-opened` / `feedback-settled` | `feedback/<date>/<platform>_<N>.md` | `backoffice:proposal-feedback` |
| `amend` | the documents in `docs` | the skill of each listed document; other documents per `backoffice-format` |

A later event whose session corrects an earlier document: also run that document's skill.

## Procedure

1. `bm.py packet <ids>`.
2. If the packet says so, `bm.py digest <ids>` and Read the digest.
3. Fetch the packet's `sources`, read-only.
4. For each event, in the packet's order, run its file skill with the Skill tool. It says what to write and which evidence to save.
5. Hand back the report. If the exit gate blocks, fix what it names and hand back again.
