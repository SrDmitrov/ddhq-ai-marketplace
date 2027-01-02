---
name: write-commit
description: Writes git commit messages in the team format `[KEY-NNN]: Imperative English message` (or `[KEY-X]: …` without a Jira ticket), with an optional short body, checks the branch name, and commits in the right checkout, including changes that live in another git worktree. Use whenever the user asks to commit, write, draft, suggest, fix or reword a commit message, squash or amend with a new message, or when you are about to run `git commit`, even if they do not mention the format or the worktree.
---

# Write commit

Goal: every commit in a repository looks the same, and lands in the checkout that holds the change.

If the repository's CLAUDE.md or its history clearly uses another commit or branch format, follow
that format instead of the one below. The steps still apply.

## Steps

1. **Find the checkout.** Run `git worktree list`. The change may live in a linked worktree (for
   example, one a worker subagent used) and not in the session's directory. Take the worktree from
   the user's request or the conversation, and confirm it with `git -C <path> status --short`. If
   several checkouts have changes and the request does not settle which one, ask.
2. **Read the change** in that checkout. Run `git status` and `git diff --staged` (or `git diff` when
   nothing is staged, and say so). The message describes what is staged, not the whole branch. From
   outside the worktree, use `git -C <path>`: reading works from anywhere.
3. **Find the ticket key.** Take it from that checkout's branch (`git branch --show-current`):
   `bugfix/SHFY-475-catering-date-picker` gives `SHFY-475`. If the user names a ticket, theirs wins.
   No ticket in the branch or request: use the project code with `X` (`SHFY-X`), taking the code from
   the branch or from `git log`. Never invent a number or a project code.
4. **Check the branch name** (see below) and warn once if it breaks the rules. Do not rename it.
5. **Write the message** with the rules below.
6. **Deliver.** Show the message in a code block. Commit only when the user's request asked to
   commit, as described in the next section.

## Committing

The sandbox lets a session write only to the git folder of the checkout it is in. From outside,
`git -C <worktree> commit` fails with `index.lock': Operation not permitted`, and `git fetch` fails
on `FETCH_HEAD` the same way. So enter the worktree first; do not try `git -C` and recover.

1. **Enter**, only if the change is in a worktree the session is not in: call `EnterWorktree` with
   `path: <worktree>` (load it with `ToolSearch` if it is deferred). This skill is the explicit
   instruction to use that tool. Never pass `name`: it creates a new worktree. `cd` is not a
   substitute, because it does not change what the sandbox allows.
2. **Sync.** Run `git fetch`, then `git pull --ff-only`. Skip the pull if the branch has no remote
   counterpart. The `restrictions` plugin, when installed, blocks the commit when the last fetch is
   older than 15 minutes, and each worktree has its own fetch record, so a fetch in the main checkout
   does not count. If the pull fails, stop and report it.
3. **Commit.** Stage only the files of this change, by name; if the user already staged some, commit
   just those. Pass the message with a heredoc so line breaks survive:

   ```bash
   git commit -F - <<'EOF'
   [SHFY-475]: Block today in the catering date picker
   EOF
   ```

   Do not add or remove trailers: local project settings own them.
4. **Verify** with `git log -1 --oneline` and `git status --short`.
5. **Go back**, only if step 1 entered a worktree, and also when the sync or the commit failed: call
   `ExitWorktree` with `action: "keep"`, never `"remove"`. If the session was in another worktree
   before, call `EnterWorktree` with that worktree's path instead. Do this before any other work,
   so later commands run where the user expects.
6. **Report** the hash, the branch and, for a worktree, its path.

If `EnterWorktree` is unavailable or rejects the path, or the commit is still denied inside the
worktree, do not look for another way around the sandbox (IDE terminal, another tool). Give the user
the command to run, `! git -C <worktree> commit …`, with the full message.

A subagent already running in its own worktree commits there directly: no enter, no exit.

## Subject line

Format: `[KEY]: Message` — key in brackets, colon, one space, message.

- **Key:** uppercase project code, then the ticket number or uppercase `X`.
  `[SHFY-X]`, never `[SHFY-x]`, `[SFHY-…]` (typo), `SHFY-123:` or `[SHFY-123]` without the colon.
- **English**, even when the ticket or the UI strings are in Spanish.
- **Imperative verb first, capitalized:** Add, Fix, Remove, Move, Rename, Show, Refactor, Update, Block.
  Not past tense (`Added`, `Fixed`) and not gerund (`Adding`). Test: the subject completes
  "If applied, this commit will …".
- **No trailing period.** Aim for 72 characters or less in total.
- **Say what changes for the code or user,** not the activity: `Fix reward chip in order detail`,
  not `review pr`, `changes` or `PR corrections`. For review fixes, name the fix:
  `Move cart decision to CartUseCase`. Use `Apply review fixes` only when the fixes are many and
  unrelated, and then add a body listing them.

## Body (only when needed)

Most commits need only the subject. Add a body when the subject cannot carry something a reviewer or
future reader needs: why the change is made, a non-obvious consequence, or a decision.

- Leave one blank line after the subject. Wrap lines at about 72 characters.
- Plain prose explaining **why**; the diff already shows what.
- A list is fine for several independent changes: one `- Imperative item` per line, same verb rules
  as the subject. Never put several bullets on one line, and never append them to the subject.
- No file-by-file changelog, no "Updated tests" filler.

Example with body:

```
[SHFY-417]: Do not fail sign-up when clearing the referral code fails

The account already exists at that point, so a DataStore write error
while clearing the code is logged instead of surfacing as a sign-up
error that would make a retry fail with a duplicated email.
```

## Branch name

Pattern: `<type>/<KEY>-<short-english-description>`

- `type` is `feature/`, `bugfix/` or `hotfix/` (hotfix only for very special cases).
- `KEY` is the project code plus the ticket number or `X`, spelled exactly.
- Description: English, lowercase words separated by `-`, never `_` or spaces.

Good: `feature/SHFY-123-add-login`, `bugfix/SHFY-475-catering-date-picker-allows-today`.

If the branch breaks the pattern (or is an integration branch such as `develop` or `main`), mention
it in one line next to the message. Renaming is the user's call.

## Examples

| Input | Output |
|-------|--------|
| Branch `bugfix/SHFY-474-talkback`, added content descriptions to purchase screen images | `[SHFY-474]: Fix TalkBack content descriptions on purchase screens` |
| No ticket, bumped target SDK | `[SHFY-X]: Bump target SDK to 36` |
| Draft `[SHFY-x]: review ux awards` | `[SHFY-X]: Adjust awards screen layout` (name the actual change) |
| Draft `[SHFY-444] Added phone code request` | `[SHFY-444]: Add phone code request` |
| Draft `[SHFY-475]: Bloquear hoy en el selector de fecha de catering` | `[SHFY-475]: Block today in the catering date picker` |
| Session in the main checkout, change in `.claude/worktrees/agent-1` on `bugfix/EPSE-201-spend-without-order` | Enter the worktree, sync, commit `[EPSE-201]: Keep network calls out of the order-creation lock`, exit with `keep` |
