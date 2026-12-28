# QA request <ref>-R<n>

The backend writes this form. The frontend session fills the fields marked `[frontend]`, in its own copy.
Never write a password or a token here.

## Header

- Request id: <ref>-R<n>
- Entry: <entry folder name>
- Round: <n>
- Sender session: <name or id>
- Platform: <android | ios | web>

## Change under test

- In the app: <what changes for the user>
- Deployed backend branch and commit: <branch> @ <commit>

## Environment

- Base URL: <url>
- Build variant: <variant>
- Verified by: <how>

## Account and state

- Account: <user id or masked email>
- Starting state: <state>

## Fixtures

| Id | Purpose | Verified by |
|---|---|---|
| <id> | <purpose> | <how> |

## Rules

- Allowed actions: <list>
- Forbidden actions: <payments, cancels, ...>
- Case order and why: <order>
- Known issues, do not report: <list>

## Cases

### <CASE-ID> (<P0 | P1 | P2>): <title>

- Preconditions: <preconditions>
- Steps:
  1. <step>
- Expected on screen: <expected, with the literal names and values of the fixtures>
- Expected API call: <method, path, fields>
- Evidence wanted: <files>

Result [frontend]:

- Status: not run
- Observed:
- API call seen:
- State before and after:
- Ids created:
- Time:
- Evidence files (relative to this file's folder):
- Note:

## Report [frontend]

- Preflight result:
- Counts:
- What unblocks each blocked case:
- Deviations:
- Findings outside the cases:
- Data created:
- Masking done:
