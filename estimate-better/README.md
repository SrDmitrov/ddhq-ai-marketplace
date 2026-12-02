# estimate-better

Estimation knowledge for AI agents. A domain skill hands the request to an estimator subagent, which
explores the tickets, docs and code in a fresh context and returns ranges with their scope, exclusions
and risks.

Estimates count pure human effort, without AI assistance.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install estimate-better@ddhq-mkpl
```

## Usage

Ask for an estimate in any project ("estimate PROJ-412 and PROJ-415"). The matching domain skill
resolves the anchor, delegates to the `estimator` subagent (Opus) and relays its report.

To override a scale for a project, copy the domain reference from `references/` to
`docs/knowledge/estimation.md` in that project and change the anchor and hours.

## Domains

| Domain | Skill | Anchor | Status |
|--------|-------|--------|--------|
| Backend | `backend-estimate` | M (~8h) = a GET endpoint end to end, without tests | Ready |
| Frontend | `frontend-estimate` | M = one screen end to end | Draft: asks for an anchor |
