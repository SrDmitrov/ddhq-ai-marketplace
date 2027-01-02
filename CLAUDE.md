# CLAUDE.md

## Repository

This repository is a Claude Code plugin marketplace (`ddhq-mkpl`, see `.claude-plugin/marketplace.json`). Each plugin lives in its own directory:

- `basics/`: ddhq's general rules and project setup for AI agents.
- `git-tools/`: git and pull request helpers (commit messages, PR descriptions, reading Bitbucket PRs).
- `restrictions/`: hooks that block dangerous git and file operations, and commits or new branches on an out-of-date checkout.
- `adbmm/`: ADB middle man, an MCP server that lets the agent drive Android emulators for integration tests and QA.
- `chat-replay/`: turns a Claude Code `/export` into an animated terminal replay, published as an artifact or standalone HTML page.
- `backoffice/`: keeps bug and proposal documentation and their backlogs up to date (backlog script, background agents, hooks).
- `estimate-better/`: estimation knowledge, a generic effort-estimate method with anchored size scales per domain.
- `handy-tools/`: small utilities for agents (image uploads, ASCII diagrams, Bash scripts).
- `mods/masker/`: masks secrets before the model reads them, using env values and betterleaks-derived rules; refuses writes that carry a mask.
- `mods/poketokenbar-utils/`: makes the PokeTokenBar floating pet follow Claude Code activity (working, waiting for input, done).

## Branching (gitflow)

- `main`: releases only. The user merges `develop` into `main` by hand, once per release. Never commit to `main`, merge into it, or open PRs against it.
- `develop`: integration branch. Never commit to it directly.
- Every change gets its own branch, created from an up-to-date `develop` before the first edit:
  - `feature/<plugin>-<short-desc>`: new rules, skills, hooks or features.
  - `bugfix/<plugin>-<short-desc>`: fixes.
  - `chore/<short-desc>`: repo-wide work (docs, CLAUDE.md, marketplace).

  One feature or bugfix per branch.
- **Hard rule:** run `git fetch` and `git pull --ff-only` before every commit and before creating a branch. A `restrictions` hook (`require_git_sync.py`) blocks a commit or a new branch when the last fetch is older than 15 minutes or the branch is behind its remote. A branch with no remote counterpart yet only needs the fetch.

## Finishing a change

When a change or update to a plugin is finished:

1. **Bump the version** in that plugin's `.claude-plugin/plugin.json` (e.g. `basics/.claude-plugin/plugin.json`), following semver:
   - patch: fixes and wording tweaks
   - minor: new rules, skills, hooks, or features
   - major: breaking changes

   Bump only once per plugin per branch: further changes to the same plugin on the same branch reuse that bump (raise its level if a later change warrants it).
2. **Commit locally** with `git commit`, freely, without asking, only on a `feature/`, `bugfix/` or `chore/` branch. Amending is allowed until the commit is pushed.
3. **Ask for confirmation before every push.** Push through the GitHub MCP, never `git push`:
   - New branch: `create_branch` from `develop` first.
   - Send every file that differs from the remote branch (`git diff --name-status origin/<branch>`) with `push_files`, as one commit with the local commit message. Deleted files go through `delete_file`.
   - Then realign the local branch with the remote: `git fetch origin`, then `git reset --keep origin/<branch> 2>&1` (see "Git and the sandbox"). The contents are identical; only the commit SHAs change.
   - The MCP cannot rewrite a pushed commit. A local amend of a pushed commit reaches GitHub as a new commit at the next push.
4. **Open the PR** after the first push, with `create_pull_request` (base `develop`). The user reviews and merges it on GitHub. Never merge it yourself.
5. **Return to `develop`** right after creating the PR: `git switch develop 2>&1`, then `git pull --ff-only origin develop 2>&1` (see "Git and the sandbox"). This rule is the explicit instruction to run that `git pull`.

### Git and the sandbox

The sandbox write-protects plugin files, so git commands that rewrite them fail. Local settings allow them to run outside it: `git switch *`, `git reset --keep *`, `git pull --ff-only *`, `git restore *`. For the exclusion to match:

- Run each one alone in its own Bash call, from the repo root, never chained with `&&` or `;`.
- End it with `2>&1`. Otherwise the caveman hook, when installed, rewrites the command and the exclusion no longer matches.

### Local git vs GitHub MCP

- Local `git`: commits and amends.
- GitHub MCP (`mcp__github__*`, declared in `.mcp.json`): pushes and every PR operation (`create_pull_request`, `update_pull_request`, reviews, comments). Never use `git push` or the `gh` CLI for these. If the MCP is not connected, stop and ask the user.
- Everything else (diffs, status, log, local branches, fetch): whatever is simplest.

## Dev testing

The GitHub marketplace serves `main` by default. See `README.md` for the two ways to get unreleased changes:

- Merged into `develop`: add the GitHub marketplace pinned to that branch (`SrDmitrov/ddhq-ai-marketplace#develop`).
- Not pushed or merged yet: add this working copy as a local marketplace (`/plugin marketplace add <path-to-this-repo>`).
