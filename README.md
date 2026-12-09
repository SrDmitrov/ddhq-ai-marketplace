# ddhq-mkpl

A small, opinionated plugin marketplace for [Claude Code](https://claude.com/claude-code). Think of it as a toolbox. Some tools are polished. Some still have the price tag on.

> **Early stage.** Things move, break and get renamed. Pin a version if you like stability. Embrace chaos if you don't.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install <plugin>@ddhq-mkpl
```

## What's in the box

| Plugin | What it does |
| --- | --- |
| `basic-setup` | ddhq's rules, guidelines, skills and hooks. The "eat your vegetables" plugin. |
| `adbmm` | ADB middle man: an MCP server that lets the agent drive Android emulators for tests and QA. Your emulator now has a babysitter. |
| `backoffice` | Keeps bug and proposal docs and their backlogs up to date, so you don't have to pretend you will. |
| `chat-replay` | Turns a Claude Code `/export` into an animated terminal replay. Relive your best prompts. And your worst. |
| `estimate-better` | A method for effort estimates with anchored size scales. "Two days" will now come with reasons. |
| `masker` | Masks secrets before the model reads them and refuses writes that carry a mask. Your `.env` stays your business. |
| `poketokenbar-utils` | Makes the PokeTokenBar pet react to Claude Code: working, waiting, done. Purely essential. |

## Contributing

Found a bug? Open an issue. Got an idea? Open an issue anyway. PRs welcome, bribes accepted in coffee.

## License

[GPL-3.0](LICENSE)
