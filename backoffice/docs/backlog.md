# backoffice backlog

Maintenance doc, not loaded by the plugin. Goals for future versions.

## Headless BM runtime

Instead of asking the main session to spawn the queued BMs at the end of the turn, the Stop hook would
launch a background `claude -p` run per queued event. It is the quietest option: no extra main-session
turn, and the run is isolated from the main session's plugins (masker, git guard). It needs a queue for
`Needs:` questions, since a headless run cannot ask the user, and it is the least proven option.

Status: deferred. v1 runs the BM as a subagent spawned at end of turn (see
[../POC_ANALYSIS.md](../POC_ANALYSIS.md), open question 4).

## PR status by webhook

`pr_status` is read from the PR host only at session start and on `sync`, so a merge shows up late when no session
runs. A webhook from GitHub or Bitbucket would push each PR change instead: a small receiver updates `pr_status`
(and queues the attention line) as soon as the PR is drafted, opened, reviewed, merged or declined. It needs a
reachable endpoint (a tunnel or a hosted relay) and a webhook per repository, which a local plugin does not have.

Status: idea, not planned.
