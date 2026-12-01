# Backend QA rules

- Call the API with curl through one evidence writer that saves status, timing, headers and body to `qa/<CASE-ID>/NN-<name>.http`. Mask tokens and cookies first.
- Query the database read-only. Save results as `.sql.tsv`.
- Server-side steps (cron, management commands, fixtures): write a script in `qa/_scripts/`. The user runs it on the server, because you have no SSH and the repo is not there. Output goes to `qa/_host/H<n>.log`. Scripts stream their progress.
- Never run the project's build or deploy commands locally unless the user allows it.
- Payments: the user pays, unless they allow test cards.
- Async effects (email, push, jobs): prove them server side (logs, queue, DB). Without inbox or device proof, the case is `partial`.
- Prefer real integration triggers (webhooks) over simulated imports.
- Caches: verify through response headers or a bypass, not by assumption.
- Check the deployed commit and the migrations before the first case.
