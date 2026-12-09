# CLAUDE.md

## Repository

This repository is a Claude Code plugin marketplace (`ddhq-mkpl`, see `.claude-plugin/marketplace.json`). Each plugin lives in its own directory:

- `basics/` (`basic-setup`): ddhq's general rules, guidelines, skills and hooks for AI agents.
- `adbmm/`: ADB middle man, an MCP server that lets the agent drive Android emulators for integration tests and QA.
- `chat-replay/`: turns a Claude Code `/export` into an animated terminal replay, published as an artifact or standalone HTML page.
- `backoffice/`: keeps bug and proposal documentation and their backlogs up to date (backlog script, background agents, hooks).
- `estimate-better/`: estimation knowledge, a generic effort-estimate method with anchored size scales per domain.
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

## Finishing a change

When a change or update to a plugin is finished:

1. **Bump the version** in that plugin's `.claude-plugin/plugin.json` (e.g. `basics/.claude-plugin/plugin.json`), following semver:
   - patch: fixes and wording tweaks
   - minor: new rules, skills, hooks, or features
   - major: breaking changes

   Bump only once per plugin per branch: further changes to the same plugin on the same branch reuse that bump (raise its level if a later change warrants it).
2. **Commit** on the branch freely, without asking. Adding commits and amending them on the branch is allowed at any time.
3. **Ask for confirmation before every push**, including the first `git push -u origin <branch>`. After amending a pushed commit, push with `--force-with-lease`, and only to the `feature/`, `bugfix/` or `chore/` branch. Plain force pushes, and any force push to `develop` or `main`, stay forbidden.
4. **Open the PR** after the first approved push: `gh pr create --base develop`. The user reviews and merges it on GitHub. Never merge it yourself.

## Dev testing

The GitHub marketplace serves `main` only. Test unreleased changes by adding this working copy as a local marketplace (`/plugin marketplace add <path-to-this-repo>`), not the GitHub repo. See `README.md`.
