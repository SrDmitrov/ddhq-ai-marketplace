# basics

ddhq's general rules and project setup for AI agents.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install basics@ddhq-mkpl
```

## Skills and commands

| Name | What it does |
| --- | --- |
| `install-rules` | Copies ddhq's rules into the project's `.claude/rules/` and asks which git operations the agent may run. |
| `install-statusline` | Installs ddhq's statusline into `~/.claude/`. Needs `jq`. |
| `onboardme` | Builds or rewrites a project's `CLAUDE.md` and its `docs/knowledge/` knowledge base, checking every fact against the code. |
| `/basics:delegate-implementation` | Hands an approved plan to a worker subagent, in a git worktree or in the main checkout. |

## Pairs well with

None of these is required.

- `restrictions`: enforces the git choice made in `install-rules`. Without it, the choice is only a written rule.
- `git-tools`: commit messages, PR descriptions and Bitbucket PRs.

## Upgrading from `basic-setup`

The marketplace entry was called `basic-setup` up to 0.30.1. If your install does not switch to the new name by itself, replace `basic-setup@ddhq-mkpl` with `basics@ddhq-mkpl` under `enabledPlugins` in your settings.

Version 0.31.0 also moved some skills to other plugins. Install the ones you use:

| Before | Now |
| --- | --- |
| `basics:write-commit` | `git-tools:write-commit` |
| `basics:pr-description` | `git-tools:pr-description` |
| `basics:read-pr-bitbucket` | `git-tools:read-pr-bitbucket` |
| `basics:script-creator` | `handy-tools:script-creator` |
| `basics:brew-coffee` | `handy-tools:brew-coffee` |
| `basics:diagram-generator` | `handy-tools:diagram-generator` |
| `basics:decision-tree-generator` | `handy-tools:diagram-generator` |
