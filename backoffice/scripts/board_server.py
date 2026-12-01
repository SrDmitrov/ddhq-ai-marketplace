"""Live backlog board, run by Claude Code as the plugin's MCP server (.mcp.json), so it lives as long as the session.

- HTTP on 127.0.0.1, one port per project (`board_port`, assigned once by setup), serving
  the page in board/ and a read-only JSON API over the docs root. Sessions of the same project share the port: the
  first one serves, the others retry every few seconds and take over when it ends.
- MCP over stdio (JSON-RPC, one message per line) with one tool, `board_url`. stdin closing ends the process.
Standard library only.
"""
import errno
import json
import mimetypes
import os
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import board  # noqa: E402
from config import PLUGIN_ROOT, ConfigError, Project  # noqa: E402

PAGE = os.path.join(PLUGIN_ROOT, "board")
STATIC = {"/": "index.html", "/board.css": "board.css", "/board.js": "board.js", "/markdown.js": "markdown.js",
          "/theme.js": "theme.js"}
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
RETRY_SECONDS = 5


class Handler(BaseHTTPRequestHandler):
    project = None
    port = 0

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype, extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, value, code=200):
        self._send(code, json.dumps(value, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        # Only same-machine names: a web page cannot reach the API through DNS rebinding.
        if self.headers.get("Host") not in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port):
            return self._send(403, "forbidden", "text/plain")
        url = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            if url.path in STATIC:
                name = STATIC[url.path]
                with open(os.path.join(PAGE, name), "rb") as fh:
                    return self._send(200, fh.read(), mimetypes.guess_type(name)[0] + "; charset=utf-8")
            if url.path == "/api/ping":
                return self._json({"checkout": self.project.checkout})
            if url.path == "/api/stamp":
                return self._json({"stamp": board.stamp(self.project)})
            if url.path == "/api/board":
                return self._json(board.payload(self.project))
            path = board.entry_path(self.project, q.get("kind"), q.get("folder"), q.get("path", ""))
            if url.path == "/api/entry" and path and os.path.isdir(path):
                return self._json({"files": board.entry_files(path)})
            if url.path == "/api/file" and path and os.path.isfile(path):
                with open(path, "rb") as fh:
                    data = fh.read()
                ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/json", "application/xml"):
                    ctype = "text/plain; charset=utf-8"
                # Entry files are untrusted content: never let them run as a page of this origin.
                return self._send(200, data, ctype, {"Content-Security-Policy": "sandbox"})
            return self._send(404, "not found", "text/plain")
        except (OSError, ValueError) as e:
            return self._json({"error": str(e)}, 500)


class Board:
    """Keeps trying to serve the project's port while the session runs."""

    def __init__(self, project):
        self.project = project
        self.port = int(project.cfg["board_port"])
        self.url = "http://127.0.0.1:%d/" % self.port
        self.server = None
        self.error = None
        handler = type("BoundHandler", (Handler,), {"project": project, "port": self.port})
        self.handler = handler
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if self.server is None:
                try:
                    self.server = ThreadingHTTPServer(("127.0.0.1", self.port), self.handler)
                    self.server.daemon_threads = True
                    threading.Thread(target=self.server.serve_forever, daemon=True).start()
                except OSError as e:
                    self.server, self.error = None, e
            time.sleep(RETRY_SECONDS)

    def holder(self):
        """'this session', 'another session of this project', or None when the port is not ours."""
        if self.server is not None:
            return "this session"
        try:
            with urllib.request.urlopen(self.url + "api/ping", timeout=2) as resp:
                if json.load(resp).get("checkout") == self.project.checkout:
                    return "another session of this project"
        except (OSError, ValueError, socket.timeout):
            pass
        return None

    def describe(self):
        who = self.holder()
        if who:
            return "Backlog board: %s (served by %s)." % (self.url, who)
        if self.error and self.error.errno != errno.EADDRINUSE:
            return "The board cannot listen on 127.0.0.1:%d: %s." % (self.port, self.error)
        return ("The board port %d is taken by another program. Stop it, or set another `board_port` in "
                ".claude/backoffice.json and restart the session." % self.port)


def start():
    """A Board, or the reason there is none (no setup yet, or setup without a board port)."""
    try:
        project = Project()
    except (ConfigError, OSError, ValueError) as e:
        return str(e)
    if not project.cfg.get("board_port"):
        return "no board_port in .claude/backoffice.json"
    return Board(project)


def _tool_text(state):
    if not isinstance(state[0], Board):
        state[0] = start()  # setup may have run since the session started
    if isinstance(state[0], Board):
        return state[0].describe()
    return "The backoffice board is off in this project: %s. Run /backoffice:setup first." % state[0]


def _reply(msg_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": msg_id}
    out.update({"error": error} if error else {"result": result})
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()


def handle(msg, state):
    method, msg_id = msg.get("method"), msg.get("id")
    if msg_id is None:
        return  # notification
    if method == "initialize":
        asked = (msg.get("params") or {}).get("protocolVersion")
        _reply(msg_id, {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "backoffice-board", "version": "1"}})
    elif method == "ping":
        _reply(msg_id, {})
    elif method == "tools/list":
        _reply(msg_id, {"tools": [{
            "name": "board_url",
            "description": "URL of this project's live backlog board (bugs and proposals, with entry documents). "
                           "Give it to the user when they ask to see the board or the backlog.",
            "inputSchema": {"type": "object", "properties": {}},
        }]})
    elif method == "tools/call":
        if (msg.get("params") or {}).get("name") != "board_url":
            return _reply(msg_id, error={"code": -32602, "message": "unknown tool"})
        _reply(msg_id, {"content": [{"type": "text", "text": _tool_text(state)}]})
    else:
        _reply(msg_id, error={"code": -32601, "message": "method not found: %s" % method})


def main():
    state = [start()]
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _reply(None, error={"code": -32700, "message": "parse error"})
            continue
        handle(msg, state)


if __name__ == "__main__":
    main()
