# ddhq-mkpl

A small, opinionated plugin marketplace for [Claude Code](https://claude.com/claude-code). Think of it as a toolbox. Some tools are polished. Some still have the price tag on.

> **Early stage.** Things move, break and get renamed. Pin a version if you like stability. Embrace chaos if you don't.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install <plugin>@ddhq-mkpl
```

This installs the latest release, from the `main` branch.

## What's in the box

| Plugin | What it does |
| --- | --- |
| `basics` | ddhq's rules, guidelines and project setup. The "eat your vegetables" plugin. |
| `git-tools` | Commit messages, PR descriptions and Bitbucket PRs. For a history you can read without wincing. |
| `restrictions` | Hooks that block dangerous git and file operations, and commits on a stale branch. The adult in the room. |
| `adbmm` | ADB middle man: an MCP server that lets the agent drive Android emulators for tests and QA. Your emulator now has a babysitter. |
| `backoffice` | Keeps bug and proposal docs and their backlogs up to date, so you don't have to pretend you will. |
| `chat-replay` | Turns a Claude Code `/export` into an animated terminal replay. Relive your best prompts. And your worst. |
| `estimate-better` | A method for effort estimates with anchored size scales. "Two days" will now come with reasons. |
| `handy-tools` | Small utilities: image uploads, ASCII diagrams, Bash scripts and coffee. The junk drawer, but tidy. |
| `masker` | Masks secrets before the model reads them and refuses writes that carry a mask. Your `.env` stays your business. |
| `poketokenbar-utils` | Makes the PokeTokenBar pet react to Claude Code: working, waiting, done. Purely essential. |

## Development

The repo follows gitflow:

- `main` holds releases only. `develop` is merged into it by hand, once per release.
- `develop` is the integration branch.
- Every feature or bugfix gets its own branch off `develop` (`feature/...`, `bugfix/...`, `chore/...`) and a PR back into `develop`.

### Testing unreleased changes

**Add the marketplace from your local clone, not from the GitHub repo.** The GitHub marketplace only ever serves `main`, so it never has your unreleased changes.

```
/plugin marketplace add /path/to/ddhq-ai-marketplace
/plugin install <plugin>@ddhq-mkpl
```

Plugins then load from your working tree, on whatever branch you have checked out. Both sources register as `ddhq-mkpl`. Remove the GitHub one from the project first (`/plugin marketplace remove ddhq-mkpl`), or test in a separate project.

## Contributing

Found a bug? Open an issue. Got an idea? Open an issue anyway. PRs welcome (against `develop`, please), bribes accepted in coffee.

## License

[GPL-3.0](LICENSE)
