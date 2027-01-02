# git-tools

Git and pull request helpers for AI agents.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install git-tools@ddhq-mkpl
```

## Setup

`read-pr-bitbucket` needs the Atlassian MCP server, connected to an account that can read the repository. The rest needs only `git`.

## Skills and commands

| Name | What it does |
| --- | --- |
| `write-commit` | Writes commit messages in the team format, `[KEY-NNN]: Imperative English message`, and commits in the right checkout or worktree. |
| `read-pr-bitbucket` | Reads Bitbucket pull requests: details, diff, comments, tasks and merged-PR history. |
| `/git-tools:pr-description` | Writes a PR description, in Spanish, from the changes in the current branch or in the branch given as argument. |

## Pairs well with

None of these is required.

- `basics`: project rules for the agent, including which git operations it may run.
- `restrictions`: hooks that enforce those git rules.
- `backoffice`: `pr-description` takes the task description from its bug and proposal docs when the project has them.
