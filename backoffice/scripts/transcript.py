"""Read a Claude Code transcript JSONL: a markdown digest of a time window, the pasted images, the agent report."""
import base64
import json
import os
import re

SYSTEM_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
SKIP_USER = ("<task-notification>", "<local-command-caveat>", "<command-name>", "<local-command-stdout>")
IMAGE_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/gif": "gif", "image/webp": "webp"}
IMAGE_MARK = re.compile(r"\[Image #(\d+)\]")


def records(path):
    """Transcript records (dicts) in file order; unreadable lines are skipped."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                yield rec


def _trunc(text, limit):
    text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " ...[truncated %d chars]" % (len(text) - limit)


def _clean(text):
    return SYSTEM_REMINDER.sub("", text or "").strip()


def _result_text(content, limit):
    if isinstance(content, str):
        return _trunc(_clean(content), limit)
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(_clean(block.get("text", "")))
        elif isinstance(block, dict) and block.get("type") == "image":
            parts.append("[image]")
    return _trunc("\n".join(p for p in parts if p), limit)


def _render(rec, max_result, state):
    msg = rec.get("message") or {}
    content = msg.get("content")
    out = []
    if rec.get("type") == "user" and not rec.get("isMeta"):
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        ids = list(rec.get("imagePasteIds") or [])
        for block in content or []:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text":
                text = _clean(block.get("text", ""))
                if text and not text.startswith(SKIP_USER) and text != state.get("last_user"):
                    out.append("USER: " + text)
                    state["last_user"] = text
            elif kind == "image":
                out.append("[image block: paste id %s]" % (ids.pop(0) if ids else "?"))
            elif kind == "tool_result":
                text = _result_text(block.get("content"), max_result)
                if text:
                    out.append("RESULT: " + text)
    elif rec.get("type") == "assistant" and isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and block.get("text", "").strip():
                out.append("ASSISTANT: " + block["text"].strip())
            elif block.get("type") == "tool_use":
                args = json.dumps(block.get("input"), ensure_ascii=False, separators=(",", ":"))
                out.append("TOOL %s: %s" % (block.get("name"), _trunc(args, 400)))
    return out


def digest(path, since=None, max_result=1500, max_bytes=150000):
    """(markdown, last_timestamp, omitted_bytes). Records at or before `since` are skipped; when the window is larger
    than max_bytes, the oldest part is dropped and reported."""
    chunks, state, last_ts = [], {}, since or ""
    for rec in records(path):
        ts = rec.get("timestamp") or ""
        if ts:
            last_ts = max(last_ts, ts)
        if since and ts and ts <= since:
            continue
        lines = _render(rec, max_result, state)
        if lines:
            chunks.append("## %s\n\n%s\n" % (ts, "\n\n".join(lines)))
    total, kept, size = sum(len(c) for c in chunks), [], 0
    for chunk in reversed(chunks):
        if size + len(chunk) > max_bytes and kept:
            break
        kept.append(chunk)
        size += len(chunk)
    kept.reverse()
    omitted = total - size
    head = "<!-- %d bytes of older session content omitted (size cap) -->\n\n" % omitted if omitted else ""
    return head + "\n".join(kept), last_ts, omitted


def images(path, outdir, since=None, wanted=None):
    """Write pasted images after `since` to outdir as image_<N>.<ext>; return [(n, path, ts, bytes)]."""
    os.makedirs(outdir, exist_ok=True)
    found, seen, counter = [], set(), 0
    for rec in records(path):
        if rec.get("type") != "user":
            continue
        content = (rec.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        ts = rec.get("timestamp") or ""
        blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "image"]
        ids = [i for i in (rec.get("imagePasteIds") or []) if isinstance(i, int)]
        if not ids:
            ids = [int(m) for b in content if isinstance(b, dict) and b.get("type") == "text"
                   for m in IMAGE_MARK.findall(b.get("text", ""))]
        for block in blocks:
            counter += 1
            n = ids.pop(0) if ids else counter
            if (since and ts and ts <= since) or n in seen or (wanted and n not in wanted):
                continue
            source = block.get("source") or {}
            try:
                data = base64.b64decode(source.get("data", ""))
            except (ValueError, TypeError):
                continue
            seen.add(n)
            target = os.path.join(outdir, "image_%d.%s" % (n, IMAGE_EXT.get(source.get("media_type"), "png")))
            with open(target, "wb") as fh:
                fh.write(data)
            found.append((n, target, ts, len(data)))
    return found


def last_report(path):
    """Text of an agent's last report: its last SubagentHandback-style tool input, else its last assistant text."""
    report = ""
    for rec in records(path):
        if rec.get("type") != "assistant":
            continue
        content = (rec.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and "handback" in (block.get("name") or "").lower():
                values = [v for v in (block.get("input") or {}).values() if isinstance(v, str)]
                if values:
                    report = max(values, key=len)
            elif block.get("type") == "text" and block.get("text", "").strip():
                report = block["text"]
    return report.strip()
