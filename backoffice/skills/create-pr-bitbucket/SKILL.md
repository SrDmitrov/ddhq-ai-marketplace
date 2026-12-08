---
name: create-pr-bitbucket
description: Open a Bitbucket pull request for a backoffice entry (bug or proposal) in the main session, through the Atlassian MCP - writes the description from the entry and the diff, creates the PR and records it with pr-opened. Use when the user asks to create or open a PR and the remote is on bitbucket.org.
---

# Create PR on Bitbucket

Load `backoffice:create-pr` and follow its steps 1 to 6. Then create the PR here and go on with its step 7.

## MCP

- Remote: `git remote get-url origin`. `workspaceId` and `repoId` come from it (`git@bitbucket.org:<workspace>/<repo>.git` or `https://bitbucket.org/<workspace>/<repo>`).
- Pick the Atlassian MCP server by the remote URL as the user's rules say (for example, a workspace named in a server's rule). No rule matches: ask which server. Never fall back to the other server.
- `cloudId`: `getAccessibleAtlassianResources`, once per session.
- Operation: `discover("create a bitbucket pull request")` gives `createBitbucketRepoPullRequest`. Use the name discover returns.

## Create

Run it with `executeWrite`, `cloudId` top level:

- `inputs`: `workspaceId`, `repoId`, `title`, `sourceBranch`, `targetBranch`, `description`, `draft` (the user's choice), `reviewers` only when the user named them.
- `responseFields`: `["id", "links.html.href", "state", "destination.branch.name"]`.

Tell the user the PR link.

## Errors

- `403 Forbidden`: the MCP token lacks Bitbucket write. Do not retry. Tell the user to re-authenticate the server with `/mcp`, granting Bitbucket write, and give them the title and description for manual creation. Retry once after they re-authenticate.
- Any other error: report it and stop. A PR created by hand: ask for its URL, then submit `pr-opened`.
