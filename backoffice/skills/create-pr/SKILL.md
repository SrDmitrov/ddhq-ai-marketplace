---
name: create-pr
description: Shared procedure to write a pull request for a backoffice entry (bug or proposal) - branches, task, changes, template, description - and record it. Loaded by the provider skills (create-pr-bitbucket); to open a PR, use the provider skill for the repository's remote.
user-invocable: false
---

# Create PR

The provider-independent part of opening a PR for an entry. The provider skill (`create-pr-<provider>`) runs these steps, then creates the PR on its host. Handoff events go through `bug-handoff` or `proposal-handoff`, by kind.

## 1. Branches

- Source: the branch the user named; otherwise the entry's `branch` in its backlog row. Neither: ask whether to use the checked-out branch or another one.
- A branch other than the checked-out one: verify it with `git rev-parse --verify <branch>`, then `origin/<branch>`. Neither exists: stop and ask. Never check it out or create a worktree: read it with `git diff`, `git log`, `git ls-tree -r --name-only <branch>` and `git show <branch>:<path>`.
- Target: `branches.integration` from `.claude/backoffice.json`. Missing: the main development branch from `git branch -a` and the project docs (`develop`, `development`), never `main` or `master`. Unsure: stop and ask.
- The source must be pushed and up to date: `git rev-parse <source> origin/<source>` gives the same commit. Otherwise ask the user to push. Never push yourself.

## 2. Task

- The entry's own folder: `description.md`, `diagnosis.md` (bugs) or `analysis.md` (proposals), `plan.md`, and its QA results.
- No entry matches the branch: search the `bugs/`, `features/` and `proposals/` folders (usually under `docs/`), the working copy first, since task docs are often uncommitted; for another branch, also with `git ls-tree`. Match by branch name, ticket id or topic; a folder named before its ticket existed may lack the id. None matches, or several match equally: stop and ask the user for the task. Never guess.

## 3. Changes

Run `git diff <target>...<source>` and `git log <target>..<source>`. Read enough of the changed code to explain it.

## 4. Template

- The project's `docs/pr-template.md`: use it.
- Missing: show the stack's default template from `${CLAUDE_PLUGIN_ROOT}/skills/create-pr/references/` (by `home_platform` in `.claude/backoffice.json`) and ask the user to confirm it. Declined, or no default for the stack: stop.

Defaults:
- Android: `references/android.md`

## 5. Description

- Audience: external reviewers without project context. Self-contained, since it is the PR description: never reference files (entry docs, plans), include their content instead.
- Language: Spanish, unless the project docs set another.
- Title: one line, no trailing period. Follow the repository convention from its recent merged PRs or commits; otherwise `[<REF>]: <title>` with the entry's tracker reference.
- Fill the template's fields. Without a template mapping, write:
  - Ticket: the tracker issue link.
  - Descripción: the task, then a 3-4 line summary of the changes against the target, tied to the task (for a bug, its cause).
  - Desarrollo: bullets, 1-2 lines each.
- Checklists: mark only the points that apply and were done, as the template says; leave the rest empty. Add the verification (unit tests, QA results) where the template asks for validation.
- A screenshots field with no new views: "no aplica, sin vistas nuevas".
- End with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.

## 6. Confirm

Show the user the title, the description in one fenced Markdown block, source and target, and the reviewers. Ask with AskUserQuestion:
- Draft or ready for review.
- Reviewers: the ones the user names, or none.

Create nothing before the user approves. The provider skill then creates the PR.

## 7. Record

After the PR exists, submit `pr-opened` through the kind's handoff skill: `pr` (the PR URL) and `facts` with the PR id, source, target, draft or not, and the final description. The entry keeps its status: `merged` comes later, after QA.
