---
name: proposal-pull-request
description: Procedure to write or update a proposal entry's pull-request.md, the trace of its pull request (events pr-opened, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-pull-request

Writes `pull-request.md`: the trace of the entry's pull request. You transcribe the PR; you never write or improve its description.

## When

- `pr-opened`: create the file.
- `amend` naming `pull-request.md`: update it (a new description, a retarget, notes the user wants kept).

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-pull-request/assets/pull-request.md`. Read it every run.
- The packet `pr` (the PR link), `facts` and `sources`, and the digest since the checkpoint.

## Rules

- The PR link from the packet `pr` goes on the `**PR:**` line, the first link in the file: `bm.py sync` reads the PR status from it.
- The status is not written here: it lives in the backlog column `pr_status`.
- `Descripción`: the PR description as it stands, verbatim, from the packet or the session. Replace it on each update; never keep old versions.
- `Notas`: only what the user asked to keep with the PR (reviewers, review outcomes, follow-ups), each with its date.
- The description missing from both packet and session: `Needs: the PR description`.

## Evidence

None.
