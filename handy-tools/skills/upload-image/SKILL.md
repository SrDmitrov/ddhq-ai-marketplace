---
name: upload-image
description: Uploads a local image to imageupload.app and returns a public URL ready to embed. Use whenever a local image (screenshot, photo, GIF, mockup, chart) has to reach a place that takes only text or links, even if the user never says "upload" - PR and issue descriptions or comments, emails, chat messages, tickets, wikis, and Markdown or HTML about to be shared. For example "add this screenshot to the PR", "put these pictures in the email" or "send them this image" through a tool without attachments. Do not use it for Markdown or HTML that stays local (a README in the repo, personal notes), where a relative path works, unless the user asks for a URL.
---

# Upload image

Turn a local image into a public URL on `imageupload.app` and embed it where it is needed.

## 1. Check that an upload is needed

- If the destination supports attachments and your tools can use them, attach the image there instead.
- If the image already has a URL its readers can open, use that URL.

## 2. Check that it is safe to publish

The link is public and the API returns no delete URL, so treat an upload as permanent.

- Look at the image first.
- Go ahead if the user asked for this image to be shared.
- Ask first if uploading was your own idea, or if the image shows secrets, personal data or internal systems.

## 3. Check the token

The API key is read from `IMAGEUPLOAD_TOKEN`. Check only that it is set. Printing it would leave the key in the transcript.

```bash
[ -n "$IMAGEUPLOAD_TOKEN" ] && echo set || echo missing
```

If it is missing, stop and tell the user to:

1. Create an API key at https://imageupload.app/en/account.
2. Add `IMAGEUPLOAD_TOKEN` to `env` in `~/.claude/settings.json` (preferred), or `export` it in `.zshrc` / `.bashrc`.
3. Restart Claude Code.

The user edits that file themselves. Ask them not to paste the key in the chat.

## 4. Upload

Upload one image per call, so that each URL maps clearly to its file and one failure does not affect the rest.

```bash
file="/path/to/image.jpeg"
printf 'Authorization: Bearer %s\n' "$IMAGEUPLOAD_TOKEN" |
  curl -sS -X POST "https://imageupload.app/api/1/upload" \
    -H @- \
    -F "images=@\"$file\""
```

- Keep the header piped through `-H @-`: as a `curl` argument, the key would be visible in the process list.
- Keep the inner quotes: without them, curl splits the path at commas and semicolons.
- The limit is 32MB per file.
- In a sandbox, two hosts must be allowed: `imageupload.app` (upload) and `i.imageupload.app` (the check in step 5). If the sandbox blocks them, ask the user to add both to `sandbox.network.allowedDomains` in `~/.claude/settings.json`:

  ```json
  { "sandbox": { "network": { "allowedDomains": ["imageupload.app", "i.imageupload.app"] } } }
  ```

## 5. Read the response

```json
{"status":200,"success":true,"data":{"url_viewer":"https://imageupload.app/i/<id>","url":"https://i.imageupload.app/<id>.jpeg"}}
```

- Require `success: true`.
- `data.url` is the image and `data.url_viewer` is its page. Copy both from the response, because a URL built by hand may point nowhere.
- Before sharing, check that `data.url` answers 200:

  ```bash
  curl -sS -o /dev/null -w '%{http_code}\n' "<data.url>"
  ```

## 6. Errors

| Code | Cause |
|------|-------|
| 100, 110, 120 | Token: missing, invalid, or its user was not found |
| 130 | File over 32MB |
| 140 | No image received: wrong path or field name |

Report the error to the user. Do not switch to another image host: the user chose where their images go.

## 7. Embed

Write alt text that says what the image shows, so the message still makes sense when the image does not load.

- **Markdown**: `[![alt](url)](url_viewer)`
- **HTML**: `<a href="url_viewer"><img src="url" alt="alt"></a>`. In emails, add a `width`, because large images otherwise overflow.
- **Plain-text messaging**: the bare `url`, which most platforms preview.
