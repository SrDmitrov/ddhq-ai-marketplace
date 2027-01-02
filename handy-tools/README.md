# handy-tools

Small utilities for AI agents.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install handy-tools@ddhq-mkpl
```

## Setup

`upload-image` needs an API key from [imageupload.app](https://imageupload.app/en/account) in `IMAGEUPLOAD_TOKEN`. Add it to `~/.claude/settings.json` (preferred):

```json
{
  "env": {
    "IMAGEUPLOAD_TOKEN": "<your key>"
  }
}
```

Or `export` it in `.zshrc` / `.bashrc`. Then restart Claude Code.

If you use the Bash sandbox, also allow the two hosts the skill calls, in the same settings file. If `allowedDomains` already exists, add them to its list:

```json
{
  "sandbox": {
    "network": {
      "allowedDomains": ["imageupload.app", "i.imageupload.app"]
    }
  }
}
```

## Skills

| Skill | What it does |
| --- | --- |
| `upload-image` | Uploads a local image and returns a public URL to embed in PRs, emails, messages, Markdown or HTML. Uploaded links are public. |
