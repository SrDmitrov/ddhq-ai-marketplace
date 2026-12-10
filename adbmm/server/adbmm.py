# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==1.28.1", "pillow>=10,<12"]
# ///
"""adbmm MCP stdio server — emulator control for Claude.

Spawned by the Claude Code CLI as a normal child process, so it reaches the
adb server on 127.0.0.1:5037 even though the Bash tool (sandboxed) cannot.

No wildcard shell tool: every tool builds a fixed argv. Emulator-only serials
(^emulator-\\d+$) — a plugged-in physical phone can never be driven, because
logcat/screenshots can carry credentials and customer data into model context.
Credential values are redacted when the UI dump is parsed, and screenshots
refuse (or mask) screens that show credential fields.
"""

import asyncio
import atexit
import functools
import inspect
import io
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PILImage, ImageDraw

# Sent to Claude Code at connect and shown in the system prompt. Claude Code cuts long text,
# so test_adbmm.py caps its size.
INSTRUCTIONS = (Path(__file__).parent / "INSTRUCTIONS.md").read_text(encoding="utf-8")



class StrictFastMCP(FastMCP):
    """FastMCP that refuses unknown tool arguments.

    FastMCP's argument models ignore extra keys, so a misspelled or invented argument
    (for example logcat(package=...) before it existed) ran with it silently dropped.
    """

    async def call_tool(self, name, arguments):
        tool = self._tool_manager.get_tool(name)
        if tool is not None:
            known = tool.parameters.get("properties", {})
            unknown = sorted(set(arguments or {}) - set(known))
            if unknown:
                raise ValueError(
                    f"{name}: unknown argument(s) {', '.join(unknown)}. "
                    f"Accepted: {', '.join(known) or 'none'}."
                )
        return await super().call_tool(name, arguments)


mcp = StrictFastMCP("adbmm", instructions=INSTRUCTIONS)

DEFAULT_TIMEOUT = 20.0
MAX_TEXT_CHARS = 60000
MAX_LABEL_CHARS = 80
# get_state limits per mode, for both the element list and `Text:`:
# (max entries per list, max chars per line or None for no cut).
SCREEN_TEXT_MODES = {"optimal": (10, MAX_LABEL_CHARS), "full": (20, None)}
ScreenTextMode = Literal["optimal", "full"]
# A clickable scrollable container merges at most this many child labels (a list is not a label).
MERGE_SCROLLABLE_MAX_PARTS = 3
PROJECT_ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
SCREENSHOT_FORMATS = ("png", "jpg")
# Only debug install tasks are reachable, so release/signing tasks cannot run.
BUILD_VARIANT_RE = re.compile(r"^[a-z][A-Za-z0-9]*Debug$|^debug$")
BUILD_MODULE_RE = re.compile(r"^[A-Za-z0-9_-]+(:[A-Za-z0-9_-]+)*$")
BUILD_LOG_TAIL_LINES = 20

EMULATOR_SERIAL_RE = re.compile(r"^emulator-\d+$")
COMPONENT_RE = re.compile(r"^[A-Za-z0-9_.]+/\.?[A-Za-z0-9_.$]+$")
PACKAGE_RE = re.compile(r"^[A-Za-z0-9_.]+$")
SAVE_AS_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
TAG_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
FOCUS_RE = re.compile(r"mCurrentFocus=.*?\s([\w.]+/[\w.$]+)\}")
FOCUSED_APP_RE = re.compile(r"mFocusedApp=.*?\s([\w.]+/[\w.$]+)")
AWAKE_OFF_RE = re.compile(r"\bmAwake=false\b")
SCREEN_OFF_RE = re.compile(r"\bscreenState=SCREEN_STATE_OFF\b")
KEYGUARD_SHOWING_RE = re.compile(r"\bisKeyguardShowing=true\b")
PIN_RE = re.compile(r"^\d{4,16}$")
UNLOCK_BOUNCER_DELAY_S = 1.0
UNLOCK_POLLS = 6
UNLOCK_POLL_INTERVAL_S = 0.5
WM_SIZE_RE = re.compile(r"(\d+)x(\d+)")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# Credential fields must never reach the model context. Matched against a node's
# resource-id and content-desc; password="true" nodes are redacted regardless.
SENSITIVE_LABEL_RE = re.compile(
    r"secret|password|passwd|token|client_id|clientid|api_?key|credential|auth"
    r"|card_?number|cc_?num|cvc|cvv|expir|iban",
    re.IGNORECASE,
)
REDACTED_PLACEHOLDER = "<redacted>"

DUMPSYS_ALLOWLIST = {"window", "activity", "package", "display", "battery", "input_method"}
LOGCAT_PRIORITIES = {"V", "D", "I", "W", "E", "F", "S"}
SCROLL_DIRECTIONS = {"up", "down", "left", "right"}

# TalkBack. `input` injections bypass its touch exploration (taps click directly), so its
# gestures go through the emulator console (`adb emu event send`), which feeds the virtual
# touchscreen. Console codes are numeric: the EV_SYN alias is missing.
TALKBACK_PACKAGE = "com.google.android.marvin.talkback"
TALKBACK_SERVICE = f"{TALKBACK_PACKAGE}/{TALKBACK_PACKAGE}.TalkBackService"
TalkBackAction = Literal[
    "on", "off", "focus", "next", "previous", "activate", "scroll_forward", "scroll_back", "state",
]
TALKBACK_BIND_POLLS = 20
TALKBACK_BIND_POLL_INTERVAL_S = 0.5
TALKBACK_LOG_LINES = 50
# A UI dump (uiautomator) restarts TalkBack, which resets its focus; touches sent before it is
# back are lost.
TALKBACK_RESTART_S = 3.0
TOUCH_ABS_MAX = 32767  # virtio multi-touch range on the emulator, both axes
EV_SYN = "0:0:0"
EV_ABS = 3
ABS_MT_SLOT, ABS_MT_TOUCH_MAJOR, ABS_MT_POSITION_X, ABS_MT_POSITION_Y = 47, 48, 53, 54
ABS_MT_TRACKING_ID, ABS_MT_PRESSURE = 57, 58
# The slot keeps its last pressure, 0 after a cold boot; a touch at pressure 0 is ignored.
TOUCH_PRESSURE = 100
TALKBACK_SPOKEN_RE = re.compile(r"TYPE_VIEW_ACCESSIBILITY_FOCUSED.*?ttsOutput=\s*\{?(.*?)\}?\s*$")
TALKBACK_FOCUS_LINE_RE = re.compile(r"AccessibilityFocused\{")
TALKBACK_BOUNDS_RE = re.compile(r"boundsInScreen:\s*Rect\(([^)]*)\)")
TALKBACK_VIEW_ID_RE = re.compile(r"viewIdResName:\s*([^;]+);")
TALKBACK_CLASS_RE = re.compile(r"className:\s*([^;]+);")
TALKBACK_BYPASS_NOTE = (
    "Note: TalkBack is on, but this input bypasses it (direct click, no focus). "
    "Use talkback(...) to test the screen-reader flow."
)
PRESS_KEY_ALLOWLIST = {
    "BACK": "KEYCODE_BACK",
    "HOME": "KEYCODE_HOME",
    "ENTER": "KEYCODE_ENTER",
    "TAB": "KEYCODE_TAB",
    "DEL": "KEYCODE_DEL",
    "APP_SWITCH": "KEYCODE_APP_SWITCH",
    "MENU": "KEYCODE_MENU",
    "SEARCH": "KEYCODE_SEARCH",
    "DPAD_UP": "KEYCODE_DPAD_UP",
    "DPAD_DOWN": "KEYCODE_DPAD_DOWN",
    "DPAD_LEFT": "KEYCODE_DPAD_LEFT",
    "DPAD_RIGHT": "KEYCODE_DPAD_RIGHT",
    "VOLUME_UP": "KEYCODE_VOLUME_UP",
    "VOLUME_DOWN": "KEYCODE_VOLUME_DOWN",
    # WAKEUP is idempotent; POWER is deliberately absent (it toggles the screen off).
    "WAKEUP": "KEYCODE_WAKEUP",
}
WAIT_FOR_MAX_S = 15.0
WAIT_FOR_POLL_S = 0.5
# network(): toggle name -> (shell argv, completed with enable/disable; global setting with its state).
NETWORK_TOGGLES = {
    "airplane": (["cmd", "connectivity", "airplane-mode"], "airplane_mode_on"),
    "wifi": (["svc", "wifi"], "wifi_on"),
    "data": (["svc", "data"], "mobile_data"),
}
# wifi_on: 1 on, 2 on despite airplane mode, 3 off because of airplane mode.
NETWORK_ON_VALUES = {"1", "2"}
RUN_STEPS_MAX = 50

# Emulators this server started: serial -> (process, headless, avd name).
_spawned: dict[str, tuple[subprocess.Popen, bool, str]] = {}
# Emulators with TalkBack on, seen or set by this server; turned off on stop and server exit.
_talkback_on: set[str] = set()
# Consecutive build_install failures; reset on success.
_build_failures = 0
# Idle stop of headless emulators: minutes without a tool call (0 disables).
IDLE_SHUTDOWN_MIN = float(os.environ.get("ADBMM_IDLE_SHUTDOWN_MIN", "5"))
IDLE_CHECK_S = 30
# Overall deadline of one tool call (s), so a stuck call returns an error long before the
# client's own abort. None: the tool is bounded by its own timeout parameters.
TOOL_DEADLINE_S = 90
TOOL_DEADLINES = {"build_install": None, "start_emulator": None, "run_steps": 600}
# Tool calls running now, and when the last one ended (time.monotonic()).
_inflight = 0
_last_activity = time.monotonic()
# Notes for the agent (idle stops), prepended to the next text tool result.
_pending_notes: list[str] = []
_watchdog_task: asyncio.Task | None = None


@dataclass
class Trace:
    """One QA flow: its logcat file and the adb logcat stream writing into it."""

    path: Path
    proc: subprocess.Popen


# Latest flow stream by serial.
_traces: dict[str, Trace] = {}
# Every flow log recorded by this server, kept after the flow ends for trace_status/trace_save.
_flow_logs: list[Path] = []


# --------------------------------------------------------------------------
# adb resolution and process execution — the ONLY subprocess path for adb
# (plus `emulator -list-avds`); the emulator itself is spawned by start_emulator.
# --------------------------------------------------------------------------

def _default_sdk_root() -> str | None:
    """Android Studio's default SDK location for this OS, or None if unknown."""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Android/sdk")
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        return os.path.join(local_app_data, "Android", "Sdk") if local_app_data else None
    return os.path.expanduser("~/Android/Sdk")


def _resolve_sdk_binary(subdir: str, name: str) -> str:
    """Resolve an SDK binary: $ANDROID_HOME -> $ANDROID_SDK_ROOT -> OS default SDK root -> PATH.

    A leading `~` in the env vars is expanded. Raises ValueError, listing every path tried,
    if the binary cannot be found.
    """
    file_name = name + ".exe" if sys.platform == "win32" else name
    roots = [os.environ.get(var) for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT")]
    roots.append(_default_sdk_root())
    tried = []
    for sdk_root in filter(None, roots):
        candidate = os.path.join(os.path.expanduser(sdk_root), subdir, file_name)
        if os.path.isfile(candidate):
            return candidate
        tried.append(candidate)

    which_result = shutil.which(name)
    if which_result:
        return which_result
    tried.append("PATH")

    raise ValueError(
        f"Could not resolve {name}. Tried: {', '.join(tried)}. "
        "Set ANDROID_HOME in the project's .claude/settings.local.json env (absolute path)."
    )


def _resolve_adb() -> str:
    return _resolve_sdk_binary("platform-tools", "adb")


def _resolve_emulator() -> str:
    return _resolve_sdk_binary("emulator", "emulator")


async def _run_process(
    binary: str,
    args: list[str],
    timeout: float,
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    log_path: Path | None = None,
) -> tuple[int, bytes, bytes]:
    """Run a binary with the given argv (no shell), capturing raw stdout/stderr, with a timeout.

    Kills the child and raises ValueError on timeout, never hangs the event loop.
    With log_path, stdout and stderr (merged) go to that file and the returned bytes are empty.
    The kill (on timeout or cancellation) is not awaited: process.wait() resolves only once
    every pipe is closed, and a grandchild that inherited one can keep it open forever.
    stdin is /dev/null: the server's stdin is the JSON-RPC pipe from the client, and
    `adb shell`/`adb exec-out` forward their stdin to the device, so an inherited stdin
    lets a child swallow a client request (the call then never gets an answer).
    """
    log_file = open(log_path, "wb") if log_path else None
    try:
        process = await asyncio.create_subprocess_exec(
            binary,
            *args,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=log_file or asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT if log_file else asyncio.subprocess.PIPE,
        )
        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                process.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            raise ValueError(
                f"{os.path.basename(binary)} {' '.join(args)} timed out after {timeout}s."
            )
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass  # exited meanwhile
    finally:
        if log_file:
            log_file.close()

    return process.returncode, stdout_bytes or b"", stderr_bytes or b""


async def _run_adb(args: list[str], timeout: float = DEFAULT_TIMEOUT) -> tuple[int, bytes, bytes]:
    return await _run_process(_resolve_adb(), args, timeout)


async def _adb_shell(
    serial: str, shell_args: list[str], timeout: float = DEFAULT_TIMEOUT
) -> tuple[int, bytes, bytes]:
    return await _run_adb(["-s", serial, "shell", *shell_args], timeout=timeout)


async def _adb_exec_out(
    serial: str, args: list[str], timeout: float = DEFAULT_TIMEOUT
) -> tuple[int, bytes, bytes]:
    return await _run_adb(["-s", serial, "exec-out", *args], timeout=timeout)


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def _check(returncode: int, stderr_bytes: bytes, what: str) -> None:
    """Raise ValueError('<what> failed (exit N): stderr') when an adb command exited non-zero."""
    if returncode != 0:
        raise ValueError(f"{what} failed (exit {returncode}): {_decode(stderr_bytes).strip()}")


def _tracked(func):
    """Decorator for every tool, directly or through _returns_errors.

    Counts the call as activity for the idle watchdog while it runs, bounds it by its
    TOOL_DEADLINES entry (ValueError on expiry) and logs one line per call to stderr.
    """
    deadline = TOOL_DEADLINES.get(func.__name__, TOOL_DEADLINE_S)

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        global _inflight, _last_activity
        _inflight += 1
        started = time.monotonic()
        outcome = "ok"
        try:
            return await asyncio.wait_for(func(*args, **kwargs), deadline)
        except asyncio.TimeoutError:
            outcome = f"deadline {deadline}s"
            raise ValueError(f"{func.__name__} timed out after {deadline}s.") from None
        except BaseException as e:
            outcome = f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:200]
            raise
        finally:
            _inflight -= 1
            _last_activity = time.monotonic()
            print(
                f"adbmm {func.__name__} device={kwargs.get('device')} "
                f"{_last_activity - started:.1f}s {outcome}",
                file=sys.stderr,
                flush=True,
            )

    return wrapper


def _returns_errors(func):
    """Decorator for text tools: _tracked, plus a ValueError becomes an 'Error: ...' string result.

    It also prepends pending notes to a text result.
    """
    tracked = _tracked(func)

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            result = await tracked(*args, **kwargs)
        except ValueError as e:
            result = f"Error: {e}"
        if _pending_notes and isinstance(result, str):
            result = "\n".join([*_pending_notes, result])
            _pending_notes.clear()
        return result

    return wrapper


def _truncate(text: str, limit: int = MAX_TEXT_CHARS) -> str:
    if len(text) <= limit:
        return text
    kept, rest = text[:limit], text[limit:]
    dropped_bytes = len(rest.encode("utf-8", errors="replace"))
    return f"{kept}\n[truncated {dropped_bytes} bytes]"


def _parse_devices(raw_output: str) -> list[tuple[str, str]]:
    """Parse `adb devices -l` output into (serial, rest_of_line) pairs, state == 'device' only."""
    devices: list[tuple[str, str]] = []
    for line in raw_output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices attached"):
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state != "device":
            continue
        rest = parts[2] if len(parts) > 2 else ""
        devices.append((serial, rest))
    return devices


async def _resolve_device(device: str | None) -> str:
    """Resolve target serial: explicit arg, else the only running emulator.

    There is no session default: the main agent and every subagent share this server, and a
    request does not say which agent sent it. Only emulator serials (^emulator-\\d+$) are
    ever accepted.
    """
    if device:
        if not EMULATOR_SERIAL_RE.match(device):
            raise ValueError(
                f"Refused: '{device}' is not an emulator serial (must match ^emulator-\\d+$)."
            )
        return device

    returncode, stdout_bytes, stderr_bytes = await _run_adb(["devices", "-l"])
    _check(returncode, stderr_bytes, "adb devices -l")
    emulators = [s for s, _ in _parse_devices(_decode(stdout_bytes)) if EMULATOR_SERIAL_RE.match(s)]
    if not emulators:
        raise ValueError("No emulator running (state == 'device'); call start_emulator.")
    if len(emulators) > 1:
        raise ValueError(f"Several emulators running: {', '.join(emulators)}. Pass device=<serial>.")
    return emulators[0]


async def _get_screen_size(serial: str) -> tuple[int, int]:
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["wm", "size"])
    _check(returncode, stderr_bytes, "wm size")
    text = _decode(stdout_bytes)
    match = None
    for line in text.splitlines():
        if "Override size" in line:
            match = WM_SIZE_RE.search(line)
            break
    if not match:
        for line in text.splitlines():
            if "Physical size" in line:
                match = WM_SIZE_RE.search(line)
                break
    if not match:
        raise ValueError(f"Could not parse 'wm size' output: {text.strip()!r}")
    return int(match.group(1)), int(match.group(2))


async def _dumpsys_window(serial: str) -> str:
    """Raw `dumpsys window` text (focus and screen state are both parsed from it)."""
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["dumpsys", "window"])
    _check(returncode, stderr_bytes, "dumpsys window")
    return _decode(stdout_bytes)


def _screen_state(dumpsys_window_text: str) -> str | None:
    """'off' (screen asleep), 'locked' (keyguard showing) or None (awake and unlocked)."""
    if AWAKE_OFF_RE.search(dumpsys_window_text) or SCREEN_OFF_RE.search(dumpsys_window_text):
        return "off"
    if KEYGUARD_SHOWING_RE.search(dumpsys_window_text):
        return "locked"
    return None


async def _current_activity(serial: str, text: str | None = None) -> str:
    if text is None:
        text = await _dumpsys_window(serial)
    match = FOCUS_RE.search(text) or FOCUSED_APP_RE.search(text)
    if match:
        return match.group(1)
    raise ValueError("Could not determine current focused activity from dumpsys window.")


def _package_of(activity: str) -> str:
    """Package part of a 'package/.Activity' component string."""
    return activity.split("/", 1)[0]


# --------------------------------------------------------------------------
# UI tree — parsing and selector matching (tap/long_press are selector-first).
# --------------------------------------------------------------------------

async def _dump_ui_tree(serial: str) -> str:
    # A dump during app startup can come back without XML once; retry once before failing.
    for attempt in range(2):
        returncode, stdout_bytes, stderr_bytes = await _adb_exec_out(
            serial, ["uiautomator", "dump", "/dev/tty"]
        )
        _check(returncode, stderr_bytes, "uiautomator dump")
        text = _decode(stdout_bytes)
        start = text.find("<?xml")
        if start != -1:
            break
        if attempt == 0:
            await asyncio.sleep(0.5)
    else:
        raise ValueError("uiautomator dump did not return XML.")
    end = text.rfind(">")
    return text[start:end + 1] if end != -1 else text[start:]


def _is_sensitive(attrib: dict) -> bool:
    """True if a node's value must never leave the server.

    Two independent triggers:
      - password="true" in the uiautomator dump, i.e. inputType="textPassword".
      - resource-id or content-desc naming a credential (secret, token, client_id, ...).
    """
    if attrib.get("password") == "true":
        return True
    label = f"{attrib.get('resource-id', '')} {attrib.get('content-desc', '')}"
    return bool(SENSITIVE_LABEL_RE.search(label))


def _redact_node(attrib: dict) -> dict:
    """Replace a sensitive node's text with a placeholder, preserving structure.

    Marks the node with _redacted so the screenshot masker can find the same
    regions without re-deriving sensitivity — one source of truth.
    """
    if attrib.get("text") and _is_sensitive(attrib):
        attrib["text"] = REDACTED_PLACEHOLDER
        attrib["_redacted"] = "true"
    return attrib


def _sensitive_regions(nodes: list[dict]) -> list[tuple[str, tuple[int, int, int, int]]]:
    """(label, rect) for every node whose on-screen value was redacted."""
    regions: list[tuple[str, tuple[int, int, int, int]]] = []
    for n in nodes:
        if n.get("_redacted") != "true":
            continue
        match = BOUNDS_RE.search(n.get("bounds", ""))
        if not match:
            continue
        left, top, right, bottom = (int(g) for g in match.groups())
        if right <= left or bottom <= top:
            continue
        label = n.get("resource-id") or n.get("content-desc") or "field"
        regions.append((label, (left, top, right, bottom)))
    return regions


def _mask_regions(png_bytes: bytes, regions: list[tuple[str, tuple[int, int, int, int]]]) -> bytes:
    """Paint opaque bars over sensitive regions at full resolution.

    Solid fill, not blur: blurred text is frequently recoverable, a filled rect is not.
    Runs before downscaling so device bounds need no rescaling.
    """
    with PILImage.open(io.BytesIO(png_bytes)) as img:
        img = img.convert("RGB")
        draw = ImageDraw.Draw(img)
        width, height = img.size
        for _, (left, top, right, bottom) in regions:
            draw.rectangle(
                [max(0, left), max(0, top), min(width, right), min(height, bottom)],
                fill=(0, 0, 0),
            )
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()


def _is_interactive(node: dict) -> bool:
    return any(
        node.get(flag) == "true"
        for flag in ("clickable", "long-clickable", "scrollable", "checkable", "focusable")
    )


def _is_clickable(node: dict) -> bool:
    return node.get("clickable") == "true" or node.get("long-clickable") == "true"


def _is_layout_noise(node: dict) -> bool:
    """Unlabelled, id-less node that is only scrollable or focusable (a layout container)."""
    return not (
        node.get("label") or node.get("resource-id")
        or _is_clickable(node) or node.get("checkable") == "true"
    )


def _merge_label(nodes: list[dict], idx: int) -> str:
    """Join the non-empty text/content-desc of a node's descendants (Compose child labels).

    Nested clickable subtrees are skipped (they carry their own label). A scrollable
    container keeps at most MERGE_SCROLLABLE_MAX_PARTS parts, ending in "…". Children whose
    value went into the label are marked `_merged` (get_state's Text: line skips them).
    A sensitive node never exposes its descendants' values.
    """
    node = nodes[idx]
    max_parts = MERGE_SCROLLABLE_MAX_PARTS if node.get("scrollable") == "true" else None
    parts: list[str] = []
    capped = False
    i, end = idx + 1, node["_end"]
    while i < end and not capped:
        child = nodes[i]
        if _is_clickable(child):
            i = child["_end"]
            continue
        for value in (child.get("text", ""), child.get("content-desc", "")):
            value = " ".join(value.split())
            if not value or value in parts[-1:]:
                continue
            if max_parts is not None and len(parts) == max_parts:
                capped = True
                break
            parts.append(value)
            child["_merged"] = True
        i += 1
    if parts and _is_sensitive(node):
        return REDACTED_PLACEHOLDER
    return " ".join(parts) + (" …" if capped else "")


def _parse_ui_tree_nodes(xml_text: str) -> list[dict]:
    """Parse the UI dump into node dicts, redacting credential values at the source.

    Every consumer (ui_tree, get_state, selector matching) goes through this
    function, so a sensitive value cannot reach the caller by any path. Nodes are in
    document order and carry `_parent` (index or -1), `_end` (end of subtree) and `label`.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError(f"Could not parse UI tree XML: {e}")

    nodes: list[dict] = []

    def walk(elements: list[ET.Element], parent: int) -> None:
        for element in elements:
            if element.tag != "node":
                continue
            idx = len(nodes)
            node = _redact_node(dict(element.attrib))
            node["_parent"] = parent
            nodes.append(node)
            walk(list(element), idx)
            node["_end"] = len(nodes)

    walk([root] if root.tag == "node" else list(root), -1)

    # Document order: ancestors are labelled before their descendants look them up.
    for idx, node in enumerate(nodes):
        label = " ".join((node.get("text") or node.get("content-desc") or "").split())
        if not label and _is_clickable(node):
            label = _merge_label(nodes, idx)
        node["label"] = label
        if not label and _is_clickable(node):
            parent = node["_parent"]
            while parent != -1 and not nodes[parent]["label"]:
                parent = nodes[parent]["_parent"]
            if parent != -1:
                node["context"] = nodes[parent]["label"]  # display only, never matched
    return nodes


def _screen_package(nodes: list[dict], activity: str) -> str:
    """Package of the dumped screen (root node), else the focused activity's package."""
    return next((n["package"] for n in nodes if n.get("package")), _package_of(activity))


def _bounds_center(bounds: str) -> tuple[int, int] | None:
    match = BOUNDS_RE.match(bounds)
    if not match:
        return None
    x1, y1, x2, y2 = (int(v) for v in match.groups())
    return (x1 + x2) // 2, (y1 + y2) // 2


def _normalize(value: str) -> str:
    """NFKD without combining marks (diacritics), collapse every Unicode whitespace (NBSP,
    narrow NBSP, ...) to one space, strip, casefold."""
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.split()).casefold()


def _short_id(resource_id: str) -> str:
    """Resource id without the 'package:id/' prefix."""
    return resource_id.split(":id/", 1)[-1]


def _node_fields(node: dict) -> list[str]:
    """Normalized, non-empty text / content-desc / label of a node (the matchable fields)."""
    values = (_normalize(node.get(key, "")) for key in ("text", "content-desc", "label"))
    return [value for value in values if value]


def _field_rank(query: str, fields: list[str]) -> tuple[int, float] | None:
    """Best (tier, score) of a normalized query against normalized fields; None if no tier hits.

    Tier 1 exact, tier 2 substring, tier 3 fuzzy (all tokens present, or ratio >= 0.6).
    """
    best: tuple[int, float] | None = None
    tokens = query.split()
    for field in fields:
        if field == query:
            return 1, 1.0
        if query in field:
            rank = (2, len(query) / len(field))
        else:
            ratio = SequenceMatcher(None, query, field[:200]).ratio()
            if not (all(token in field for token in tokens) or ratio >= 0.6):
                continue
            rank = (3, ratio)
        if best is None or rank[0] < best[0] or (rank[0] == best[0] and rank[1] > best[1]):
            best = rank
    return best


def _rank_node(node: dict, resource_id: str | None, queries: list[str]) -> tuple[int, float] | None:
    """(tier, score) of a node against every given selector (AND); None if any selector misses."""
    tier, score = 1, 1.0
    if resource_id:
        node_id = node.get("resource-id", "")
        if node_id != resource_id and not node_id.endswith(":id/" + resource_id):
            ratio = SequenceMatcher(None, resource_id.lower(), _short_id(node_id).lower()).ratio()
            if not node_id or ratio < 0.6:
                return None
            tier, score = 3, ratio
    fields = _node_fields(node)
    for query in queries:
        rank = _field_rank(query, fields)
        if rank is None:
            return None
        tier, score = max(tier, rank[0]), min(score, rank[1])
    return tier, score


def _tap_target(nodes: list[dict], idx: int) -> int:
    """A non-interactive node collapses into its nearest clickable ancestor; others stay."""
    if _is_interactive(nodes[idx]):
        return idx
    parent = nodes[idx]["_parent"]
    while parent != -1:
        if _is_clickable(nodes[parent]):
            return parent
        parent = nodes[parent]["_parent"]
    return idx


def _find_candidates(
    nodes: list[dict],
    resource_id: str | None,
    text: str | None,
    content_desc: str | None,
    package: str | None,
) -> tuple[int, list[dict]]:
    """Find selector matches. Returns (tier, nodes); the first tier with hits wins.

    Tier 0 means nothing matched in any tier: the nodes are the closest guesses.
    """
    queries = [q for q in (_normalize(value) for value in (text, content_desc) if value) if q]
    best: dict[int, tuple[int, float]] = {}
    for idx, node in enumerate(nodes):
        if package and node.get("package") != package:
            continue
        rank = _rank_node(node, resource_id, queries)
        if rank is None:
            continue
        target = _tap_target(nodes, idx)
        if target not in best or (rank[0], -rank[1]) < (best[target][0], -best[target][1]):
            best[target] = rank

    if best:
        tier = min(rank[0] for rank in best.values())
        hits = [idx for idx, rank in best.items() if rank[0] == tier]
        if tier == 3:
            hits.sort(key=lambda idx: -best[idx][1])
            hits = hits[:5]
        else:
            hits.sort()
        return tier, [nodes[idx] for idx in hits]

    needle = _normalize(text or content_desc or resource_id or "")

    def similarity(node: dict) -> float:
        fields = _node_fields(node) + [_normalize(_short_id(node.get("resource-id", "")))]
        return max((SequenceMatcher(None, needle, f[:200]).ratio() for f in fields if f), default=0.0)

    pool = [
        node for node in nodes
        if (not package or node.get("package") == package)
        and _is_interactive(node) and (node.get("label") or node.get("resource-id"))
    ]
    pool.sort(key=similarity, reverse=True)
    return 0, pool[:5]


def _node_line(
    node: dict, with_class: bool = False, with_pkg: bool = False,
    max_chars: int | None = MAX_LABEL_CHARS,
) -> str:
    """Compact node description; empty fields omitted:
    "label" id=… in "context" [checked] [selected] [disabled] desc="…" class=… pkg=… center=(x,y).

    `in "context"` (nearest labelled ancestor) appears only for an unlabelled node. Labels
    are cut to max_chars (None: no cut); matching always uses the full label.
    """
    parts: list[str] = []
    label = node.get("label", "")
    if label:
        parts.append(f'"{_cut(label, max_chars)}"')
    node_id = _short_id(node.get("resource-id", ""))
    if node_id:
        parts.append(f"id={node_id}")
    if not label and node.get("context"):
        parts.append(f'in "{_cut(node["context"], max_chars)}"')
    if node.get("checked") == "true":
        parts.append("[checked]")
    if node.get("selected") == "true":
        parts.append("[selected]")
    if node.get("enabled") == "false":
        parts.append("[disabled]")
    desc = " ".join(node.get("content-desc", "").split())
    if desc and desc != label:
        parts.append(f'desc="{_cut(desc, max_chars)}"')
    if with_class and node.get("class"):
        parts.append(f"class={node['class'].rsplit('.', 1)[-1]}")
    if with_pkg and node.get("package"):
        parts.append(f"pkg={node['package']}")
    center = _bounds_center(node.get("bounds", ""))
    if center:
        parts.append(f"center=({center[0]},{center[1]})")
    return " ".join(parts)


def _candidate_lines(candidates: list[dict]) -> str:
    return "\n".join(f"[{n}] {_node_line(node, with_pkg=True)}" for n, node in enumerate(candidates, 1))


def _pick_target(
    nodes: list[dict],
    resource_id: str | None,
    text: str | None,
    content_desc: str | None,
    package: str | None,
) -> tuple[int, int, str, str]:
    """Pick the single element a selector designates: (x, y, label, pkg).

    Taps only on exactly one tier-1/2 hit. Several hits or any fuzzy hit raise with a
    candidate list; the caller decides what to tap.
    """
    if not nodes:
        raise ValueError("No UI nodes on screen.")
    if package and not any(node.get("package") == package for node in nodes):
        seen = ", ".join(sorted({node.get("package", "") for node in nodes} - {""}))
        raise ValueError(f"No UI nodes from package '{package}'; packages on screen: {seen}.")

    tier, hits = _find_candidates(nodes, resource_id, text, content_desc, package)
    if tier in (1, 2) and len(hits) == 1:
        node = hits[0]
        center = _bounds_center(node.get("bounds", ""))
        if center is None:
            raise ValueError("Matched element has no usable bounds.")
        label = node.get("label") or _short_id(node.get("resource-id", "")) or "element"
        return center[0], center[1], label, node.get("package", "")

    if tier in (1, 2):
        head = f"{len(hits)} elements matched, refusing to guess"
    elif tier == 3:
        head = "No exact match; closest fuzzy candidates"
    else:
        head = "No match; closest elements on screen"
    raise ValueError(f"{head} (nothing tapped):\n{_candidate_lines(hits[:10])}")


async def _resolve_target(
    serial: str,
    resource_id: str | None,
    text: str | None,
    content_desc: str | None,
    x: int | None,
    y: int | None,
    package: str | None,
) -> tuple[int, int, str, str]:
    """Shared by tap/long_press: selector (fresh UI dump) or raw x, y -> (x, y, label, pkg).

    pkg is empty for raw coordinates (no dump is taken to hit-test them).
    """
    if resource_id or text or content_desc:
        nodes = _parse_ui_tree_nodes(await _dump_ui_tree(serial))
        return _pick_target(nodes, resource_id, text, content_desc, package)
    if package:
        raise ValueError("package filter requires a selector (resource_id/text/content_desc).")
    if x is not None and y is not None:
        return x, y, f"({x}, {y})", ""
    raise ValueError("Provide a selector (resource_id/text/content_desc) or x, y.")


# --------------------------------------------------------------------------
# Screenshot — exec-out screencap, integer downscale via Pillow, save_as.
# --------------------------------------------------------------------------

async def _capture_screenshot(serial: str) -> bytes:
    returncode, stdout_bytes, stderr_bytes = await _adb_exec_out(serial, ["screencap", "-p"])
    _check(returncode, stderr_bytes, "screencap")
    if not stdout_bytes.startswith(PNG_MAGIC):
        raise ValueError("screencap output failed PNG magic-byte verification; refusing to return it.")
    return stdout_bytes


def _downscale_png(png_bytes: bytes, scale: int) -> tuple[bytes, int, int]:
    """Downscale a PNG by an integer factor with Pillow. Returns (png, device_width, device_height)."""
    with PILImage.open(io.BytesIO(png_bytes)) as img:
        width, height = img.size
        if scale == 1:
            return png_bytes, width, height
        small = img.convert("RGB").resize(
            (max(1, width // scale), max(1, height // scale)), PILImage.Resampling.LANCZOS
        )
        out = io.BytesIO()
        small.save(out, format="PNG")
        return out.getvalue(), width, height


def _encode_image(png_bytes: bytes, image_format: str) -> bytes:
    """Re-encode the PNG as JPEG for format "jpg"; PNG passes through."""
    if image_format == "png":
        return png_bytes
    with PILImage.open(io.BytesIO(png_bytes)) as img:
        out = io.BytesIO()
        img.convert("RGB").save(out, format="JPEG", quality=90)
        return out.getvalue()


def _validate_save_as(save_as: str, image_format: str = "png") -> Path:
    """save_as is the only host-write primitive in this server (C3)."""
    if not SAVE_AS_RE.match(save_as) or ".." in save_as or "/" in save_as or "\\" in save_as:
        raise ValueError(
            "Invalid save_as; allowed: letters, digits, '.', '_', '-' (max 64 chars), no separators."
        )
    extension = f".{image_format}"
    filename = save_as if save_as.lower().endswith(extension) else f"{save_as}{extension}"
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    resolved_dir = SCREENSHOTS_DIR.resolve()
    target = (SCREENSHOTS_DIR / filename).resolve()
    if not target.is_relative_to(resolved_dir):
        raise ValueError("Refused: resolved path escapes the screenshots directory.")
    if target.exists():
        raise ValueError(f"Refused: {target.name} already exists; refusing silent overwrite.")
    return target


# --------------------------------------------------------------------------
# Device
# --------------------------------------------------------------------------

@mcp.tool()
@_returns_errors
async def list_devices() -> str:
    """List connected Android devices/emulators whose adb state is exactly 'device'.

    Use this, never `adb devices` in Bash: the Bash sandbox cannot reach the adb server.
    """
    returncode, stdout_bytes, stderr_bytes = await _run_adb(["devices", "-l"])
    _check(returncode, stderr_bytes, "adb devices -l")

    devices = _parse_devices(_decode(stdout_bytes))
    if not devices:
        return "No devices found (state == 'device')."

    lines = [f"{len(devices)} device(s):"]
    for serial, rest in devices:
        lines.append(f"  {serial}  {rest}".rstrip())
    return "\n".join(lines)


def _free_emulator_port(raw_devices_output: str) -> int:
    """First even port in 5554-5584 with no emulator-<port> in the raw `adb devices` output."""
    taken = {int(port) for port in re.findall(r"emulator-(\d+)", raw_devices_output)}
    for port in range(5554, 5585, 2):
        if port not in taken:
            return port
    raise ValueError("No free emulator port in 5554-5584.")


def _emulator_argv(avd: str, port: int, headless: bool) -> list[str]:
    argv = ["-avd", avd, "-port", str(port)]
    if headless:
        argv += ["-no-window", "-no-audio", "-no-boot-anim"]
    return argv


def _parse_avds(raw: str) -> list[str]:
    """AVD names from `emulator -list-avds`, without INFO/WARNING noise lines."""
    lines = (line.strip() for line in raw.splitlines())
    return [line for line in lines if line and not line.startswith(("INFO", "WARNING"))]


def _emulator_log_path(serial: str) -> Path:
    return Path(tempfile.gettempdir()) / f"adbmm-{serial}.log"


def _drop_exited_emulators() -> None:
    for serial in [s for s, (proc, _, _) in _spawned.items() if proc.poll() is not None]:
        del _spawned[serial]


def _notify(message: str) -> None:
    """Post a macOS notification (fire-and-forget); no-op where osascript is missing."""
    osascript = shutil.which("osascript")
    if not osascript:
        return
    escaped = message.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.Popen(
            [osascript, "-e", f'display notification "{escaped}" with title "adb MCP"'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


TRACE_ROOTS = ("/private/tmp", "/tmp")
SECRET_KEYS = r"password|client_secret|refresh_token|access_token|token"
BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"',}]+", re.IGNORECASE)
JSON_SECRET_RE = re.compile(rf'("(?:{SECRET_KEYS})"\s*:\s*")[^"]*(")')
FORM_SECRET_RE = re.compile(rf'(?<!\w)((?:{SECRET_KEYS})=)[^&\s"]+')
MASK = "***"
PM_PACKAGE_UID_RE = re.compile(r"^package:(\S+)\s+uid:(\d+)")
# `-v threadtime`: "MM-DD HH:MM:SS.mmm  PID  TID L TAG     : message".
THREADTIME_RE = re.compile(
    r"^\d\d-\d\d (\d\d:\d\d:\d\d\.\d{3})\s+\d+\s+(\d+)\s+[VDIWEFS]\s+(.*?)\s*:(?: (.*))?$"
)
HTTP_REQUEST_RE = re.compile(r"^--> (?!END )([A-Z]+) (\S+)")
# "<-- 200 OK https://x/y (22ms, 6-byte body)"; HTTP/2 has no reason phrase.
HTTP_RESPONSE_RE = re.compile(r"^<-- (\d{3})\b.*?(\S+) \((\d+)ms")
HTTP_FAILED_RE = re.compile(r"^<-- HTTP FAILED: (.*)")
# A call the client cancelled (debounce, screen left): not a server or network failure.
HTTP_CANCELED_RE = re.compile(r"IOException: Canceled$")
# HttpLoggingInterceptor's default logger tag. Before API 29 OkHttp logs with android.util.Log
# as "OkHttp"; from API 29 (Android10Platform) it logs through java.util.logging, which
# OkHttp's AndroidLogHandler maps to "okhttp.OkHttpClient".
OKHTTP_TAGS = ("OkHttp", "okhttp.OkHttpClient")
HTTP_BODY_BYTES_RE = re.compile(r"(\d+)-byte body")
HTTP_SOURCE_SUFFIXES = {".log", ".txt", ".logcat"}
HTTP_SOURCE_MAX_BYTES = 50 * 2**20


def _mask_secrets(line: str) -> tuple[str, int]:
    """Mask Bearer tokens and secret JSON/form values in a log line; returns (line, count)."""
    total = 0
    line, count = BEARER_RE.subn(rf"\g<1>{MASK}", line)
    total += count
    line, count = JSON_SECRET_RE.subn(rf"\g<1>{MASK}\g<2>", line)
    total += count
    line, count = FORM_SECRET_RE.subn(rf"\g<1>{MASK}", line)
    return line, total + count


def _validate_trace_dir(trace_dir: str) -> Path:
    """trace_dir must be an existing absolute directory inside a temp root."""
    path = Path(trace_dir)
    if not path.is_absolute():
        raise ValueError("Refused: trace_dir must be an absolute path.")
    if not path.is_dir():
        raise ValueError(f"Refused: trace_dir {trace_dir} is not an existing directory.")
    if not _is_under(path, _temp_roots()):
        raise ValueError("Refused: trace_dir must be inside /tmp or the system temp directory.")
    return path


def _temp_roots() -> list[Path]:
    return [Path(root).resolve() for root in (*TRACE_ROOTS, tempfile.gettempdir())]


def _is_under(path: Path, roots: list[Path]) -> bool:
    resolved = path.resolve()
    return any(resolved.is_relative_to(root) for root in roots)


def _flow_logs_titled(title: str | None) -> list[Path]:
    """Flow logs of this server, all or only those recorded under `title` (any -N suffix)."""
    if title is None:
        return list(_flow_logs)
    pattern = re.compile(rf"logcat-{re.escape(_flow_slug(title))}(-\d+)?\.log")
    return [path for path in _flow_logs if pattern.fullmatch(path.name)]


def _logcat_filterspec(tags: list[str], priority: str = "V") -> list[str]:
    """Only `tags` at `priority` or above, everything else silent."""
    for tag in tags:
        if not TAG_RE.match(tag):
            raise ValueError(
                f"invalid tag {tag!r}; allowed: letters, digits, '.', '_', '-' (max 64 chars)."
            )
    return [*(f"{tag}:{priority}" for tag in tags), "*:S"]


async def _package_uid(serial: str, package: str) -> str:
    """App uid of an installed package (stable across app restarts, unlike the pid)."""
    if not PACKAGE_RE.match(package):
        raise ValueError("invalid package name.")
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(
        serial, ["pm", "list", "packages", "-U", package]
    )
    _check(returncode, stderr_bytes, "pm list packages")
    for line in _decode(stdout_bytes).splitlines():
        match = PM_PACKAGE_UID_RE.match(line.strip())
        if match and match.group(1) == package:
            return match.group(2)
    raise ValueError(f"Package {package} is not installed on {serial}.")


# --------------------------------------------------------------------------
# http_calls: OkHttp (HttpLoggingInterceptor) lines of a flow log or an Android
# Studio .logcat export, paired into one row per HTTP call.
# --------------------------------------------------------------------------

@dataclass
class LogEntry:
    time: str  # HH:MM:SS.mmm
    tid: str  # "" when the source has no thread ids
    tag: str
    message: str


@dataclass
class HttpCall:
    time: str
    tid: str
    method: str
    url: str
    status: str = "no response"  # status code, "FAILED: <reason>", "CANCELED" or "no response"
    ok: bool = False
    ms: int | None = None
    req_bytes: int = 0
    resp_bytes: int = 0
    open: bool = True


def _read_log_entries(path: Path) -> list[LogEntry]:
    """Entries of a threadtime text log, or of an Android Studio .logcat (JSON) export."""
    if path.suffix == ".logcat":
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            messages = data["logcatMessages"]
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"{path.name} is not an Android Studio .logcat export: {e}")
        entries = []
        for item in messages:
            header = item.get("header", {})
            stamp = header.get("timestamp", {})
            when = datetime.fromtimestamp(stamp.get("seconds", 0) + stamp.get("nanos", 0) / 1e9)
            time = when.strftime("%H:%M:%S.%f")[:-3]
            for line in str(item.get("message", "")).splitlines() or [""]:
                entries.append(LogEntry(time, str(header.get("tid", "")), header.get("tag", ""), line))
        return entries
    entries = []
    with open(path, encoding="utf-8", errors="replace") as source:
        for line in source:
            match = THREADTIME_RE.match(line.rstrip("\n"))
            if match:
                time, tid, tag, message = match.groups()
                entries.append(LogEntry(time, tid, tag, message or ""))
    return entries


def _pair_http_calls(entries: list[LogEntry]) -> list[HttpCall]:
    """Pair OkHttp request, response, failure and END lines into calls, in request order.

    A call's lines are logged on the thread that runs it, so a response pairs with the
    oldest open request on its thread with the same URL (then any thread), and a
    failure or END line with the latest call on its thread.
    """
    calls: list[HttpCall] = []
    last: dict[str, HttpCall] = {}

    def open_call(url: str | None, tid: str) -> HttpCall | None:
        candidates = [c for c in calls if c.open and (url is None or c.url == url)]
        same_thread = [c for c in candidates if c.tid == tid]
        if url is None:
            return (same_thread or candidates or [None])[-1]
        return (same_thread or candidates or [None])[0]

    for entry in entries:
        if entry.tag not in OKHTTP_TAGS:
            continue
        message = entry.message.strip()
        size = HTTP_BODY_BYTES_RE.search(message)
        if message.startswith("--> END "):
            if size and entry.tid in last:
                last[entry.tid].req_bytes = int(size.group(1))
        elif message.startswith("<-- END HTTP"):
            if size and entry.tid in last:
                last[entry.tid].resp_bytes = int(size.group(1))
        elif match := HTTP_FAILED_RE.match(message):
            call = open_call(None, entry.tid)
            if call:
                reason = match.group(1).strip()
                call.status = "CANCELED" if HTTP_CANCELED_RE.search(reason) else f"FAILED: {reason}"
                call.open = False
                last[entry.tid] = call
        elif match := HTTP_REQUEST_RE.match(message):
            call = HttpCall(entry.time, entry.tid, match.group(1), match.group(2))
            if size:
                call.req_bytes = int(size.group(1))
            calls.append(call)
            last[entry.tid] = call
        elif match := HTTP_RESPONSE_RE.match(message):
            code, url, ms = match.groups()
            call = open_call(url, entry.tid)
            if call:
                call.status, call.ok, call.ms, call.open = code, int(code) < 400, int(ms), False
                if size:
                    call.resp_bytes = int(size.group(1))
                last[entry.tid] = call
    return calls


def _resolve_http_source(source: str) -> Path:
    """A flow title of this server (its latest log), or a log file in the project or temp dir."""
    if "/" not in source and Path(source).suffix not in HTTP_SOURCE_SUFFIXES:
        logs = _flow_logs_titled(source)
        if not logs:
            raise ValueError(f"No flow log titled {source!r}; see trace_status.")
        return logs[-1]
    path = Path(source)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if path.suffix not in HTTP_SOURCE_SUFFIXES:
        raise ValueError(f"Refused: source must end in {', '.join(sorted(HTTP_SOURCE_SUFFIXES))}.")
    if not _is_under(path, [PROJECT_ROOT, *_temp_roots()]):
        raise ValueError("Refused: source must be inside the project or the system temp directory.")
    if not path.is_file():
        raise ValueError(f"No such file: {path}")
    if path.stat().st_size > HTTP_SOURCE_MAX_BYTES:
        raise ValueError(f"Refused: {path.name} is larger than {HTTP_SOURCE_MAX_BYTES // 2**20} MiB.")
    return path


def _http_report(
    entries: list[LogEntry], calls: list[HttpCall], slow_ms: int, marker_tags: list[str]
) -> str:
    hosts: dict[str, int] = {}
    for call in calls:
        parts = urlsplit(call.url)
        origin = f"{parts.scheme}://{parts.netloc}"
        hosts[origin] = hosts.get(origin, 0) + 1
    main = max(hosts, key=hosts.get) if hosts else ""

    def short(url: str) -> str:
        return _mask_secrets(url[len(main):] if main and url.startswith(main + "/") else url)[0]

    def kib(n: int) -> str:
        return f"{n / 1024:.2f} KiB"

    def call_line(call: HttpCall) -> str:
        line = f"{call.time} {call.method} {short(call.url)} {_cut(_mask_secrets(call.status)[0], 80)}"
        if call.ms is not None:
            line += f" {call.ms}ms"
        line += f" {kib(call.req_bytes + call.resp_bytes)}"
        if call.ms is not None and call.ms > slow_ms:
            line += " SLOW"
        return line

    # Markers and calls in log order: a call sits where its request line was logged.
    rows: list[str] = []
    by_request = iter(calls)
    for entry in entries:
        if entry.tag in marker_tags:
            rows.append(f"{entry.time} [{entry.tag}] {_cut(_mask_secrets(entry.message.strip())[0], 120)}")
        elif entry.tag in OKHTTP_TAGS and HTTP_REQUEST_RE.match(entry.message.strip()):
            rows.append(call_line(next(by_request)))

    canceled = [c for c in calls if c.status == "CANCELED"]
    failed = [c for c in calls if not c.open and not c.ok and c.status != "CANCELED"]
    pending = [c for c in calls if c.open]
    slow = [c for c in calls if c.ms is not None and c.ms > slow_ms]
    summary = (
        f"Calls: {len(calls)} (ok {len(calls) - len(failed) - len(canceled) - len(pending)}, "
        f"failed {len(failed)}, canceled {len(canceled)}, no response {len(pending)}) | total {sum(c.ms or 0 for c in calls)} ms | "
        f"total {kib(sum(c.req_bytes + c.resp_bytes for c in calls))} | slow (>{slow_ms} ms) {len(slow)}"
    )
    header = [f"Base URL: {main}" if main else "No OkHttp calls found."]
    if len(hosts) > 1:
        header.append("Hosts: " + ", ".join(f"{h} ({n})" for h, n in hosts.items()))
    return "\n".join([*header, *rows, summary])


def _flow_slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


async def _end_trace(serial: str, grace_s: float = 2.0) -> Path | None:
    """End the serial's live flow stream (grace_s to end by itself); returns its log or None."""
    trace = _traces.get(serial)
    if trace is None or trace.proc.poll() is not None:
        return None
    for _ in range(int(grace_s / 0.5)):
        if trace.proc.poll() is not None:
            break
        await asyncio.sleep(0.5)
    if trace.proc.poll() is None:
        trace.proc.terminate()
    return trace.path


def _kill_headless() -> None:
    for serial in list(_talkback_on):
        try:
            _talkback_off_sync(serial)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    for trace in _traces.values():
        if trace.proc.poll() is None:
            trace.proc.terminate()
    for serial, (proc, headless, avd) in list(_spawned.items()):
        if headless and proc.poll() is None:
            proc.terminate()
            _notify(f"Headless {avd} ({serial}) stopped: server exit")


atexit.register(_kill_headless)


async def _installed_avds() -> list[str]:
    returncode, stdout_bytes, stderr_bytes = await _run_process(
        _resolve_emulator(), ["-list-avds"], DEFAULT_TIMEOUT
    )
    _check(returncode, stderr_bytes, "emulator -list-avds")
    return _parse_avds(_decode(stdout_bytes))


async def _wait_for_boot(serial: str, timeout_s: int) -> bool:
    """Poll sys.boot_completed every 2 s. True once booted, False on timeout.

    Raises ValueError (with the log tail) if the emulator process exits first.
    """
    proc = _spawned[serial][0]
    deadline = asyncio.get_running_loop().time() + timeout_s
    while True:
        if proc.poll() is not None:
            del _spawned[serial]
            log_tail = "\n".join(
                _decode(_emulator_log_path(serial).read_bytes()).splitlines()[-15:]
            )
            raise ValueError(f"Emulator exited early (code {proc.returncode}). Log tail:\n{log_tail}")
        try:
            returncode, stdout_bytes, _ = await _adb_shell(
                serial, ["getprop", "sys.boot_completed"], timeout=5
            )
            if returncode == 0 and _decode(stdout_bytes).strip() == "1":
                return True
        except ValueError:
            pass  # not booted yet
        if asyncio.get_running_loop().time() >= deadline:
            return False
        await asyncio.sleep(2)


@mcp.tool()
@_returns_errors
async def list_avds() -> str:
    """List the Android Virtual Devices that start_emulator can launch."""
    avds = await _installed_avds()
    return "\n".join(avds) if avds else "No AVDs found."


@mcp.tool()
@_returns_errors
async def start_emulator(
    avd: str | None = None,
    headless: bool = False,
    boot_timeout_s: int = 120,
    reuse: bool = True,
) -> str:
    """Start an emulator, or reuse a running one; waits until it has booted. Returns its serial:
    pass it as `device` while more than one emulator is running.

    Normal mode reuses an emulator that is already running and spawns only if none is up;
    reuse=False spawns `avd` anyway (for a second emulator next to a running one).
    headless=True always spawns one without a window; it stops after ADBMM_IDLE_SHUTDOWN_MIN
    (default 5) minutes without a tool call, and when this server exits.
    `avd` must be a name from list_avds. If boot_timeout_s (max 300) passes first, call
    start_emulator again with the same avd to keep waiting.
    """
    boot_timeout_s = max(1, min(300, boot_timeout_s))
    returncode, stdout_bytes, stderr_bytes = await _run_adb(["devices", "-l"])
    _check(returncode, stderr_bytes, "adb devices -l")
    raw_devices = _decode(stdout_bytes)
    _drop_exited_emulators()

    serial = next((s for s, (_, _, name) in _spawned.items() if avd and name == avd), None)
    if serial is None and not headless and reuse:
        up = [s for s, _ in _parse_devices(raw_devices) if EMULATOR_SERIAL_RE.match(s)]
        if up:
            return f"Reusing {up[0]}" + (f" (also up: {', '.join(up[1:])})." if up[1:] else ".")

    if serial is None:
        avds = await _installed_avds()
        if avd not in avds:
            raise ValueError(f"avd must be one of: {', '.join(avds) or 'none installed'}.")
        # A just-spawned emulator is not in `adb devices` yet: count its port as taken too.
        port = _free_emulator_port(raw_devices + " ".join(_spawned))
        serial = f"emulator-{port}"
        try:
            with open(_emulator_log_path(serial), "wb") as log:
                proc = subprocess.Popen(
                    [_resolve_emulator(), *_emulator_argv(avd, port, headless)],
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    start_new_session=True,
                )
        except OSError as e:
            raise ValueError(f"could not start emulator: {e}")
        _spawned[serial] = (proc, headless, avd)
        if headless:
            _start_idle_watchdog()

    _, spawned_headless, spawned_avd = _spawned[serial]
    mode = "headless" if spawned_headless else "windowed"
    if not await _wait_for_boot(serial, boot_timeout_s):
        return (
            f"{spawned_avd} ({mode}) still booting as {serial}; "
            f"call start_emulator(avd={spawned_avd!r}) again to keep waiting."
        )
    _notify(f"{mode.capitalize()} {spawned_avd} running as {serial}")
    return f"Started {spawned_avd} ({mode}) as {serial}."


@mcp.tool()
@_returns_errors
async def build_install(
    variant: str = "debug",
    module: str = "app",
    device: str | None = None,
    timeout_s: int = 900,
    project_dir: str | None = None,
) -> str:
    """Build the app (debug) with Gradle and install it on the emulator.

    variant is a debug variant such as debug or devDebug; module is the Gradle module
    (default app, nested like feature:shop). Only :<module>:install<Variant> runs, from the
    project root's gradlew. project_dir builds a git worktree of the project instead (absolute,
    or relative to the project root); pass it when working in a worktree. timeout_s is
    clamped to 60-1800. Output goes to a log file in the temp dir.
    """
    global _build_failures
    if not BUILD_VARIANT_RE.fullmatch(variant):
        raise ValueError("variant must be debug or end with Debug, for example devDebug.")
    if not BUILD_MODULE_RE.fullmatch(module):
        raise ValueError("module must be a Gradle module path such as app or feature:shop.")
    root = await _build_root(project_dir)
    gradlew = root / "gradlew"
    if not gradlew.is_file():
        raise ValueError(f"No gradlew in {root}; run Claude Code from the Android project root.")
    task = f":{module}:install{variant[0].upper()}{variant[1:]}"
    serial = await _resolve_device(device)
    if not os.environ.get("JAVA_HOME"):
        raise ValueError(
            "JAVA_HOME is not set: add the project's JDK to .claude/settings.local.json env (absolute path), "
            "then reconnect adbmm (/mcp): the server reads env only at startup. "
            "On macOS, `/usr/libexec/java_home -V` lists installed JDKs."
        )
    env = {**os.environ, "ANDROID_SERIAL": serial, **_sdk_env(root)}
    timeout_s = max(60, min(1800, timeout_s))
    log_path = Path(tempfile.gettempdir()) / "adbmm-gradle.log"
    loop = asyncio.get_running_loop()
    started = loop.time()
    returncode, _, _ = await _run_process(
        str(gradlew),
        [task],
        timeout_s,
        cwd=root,
        env=env,
        log_path=log_path,
    )
    if returncode == 0:
        _build_failures = 0
        duration = round(loop.time() - started)
        where = "" if root == PROJECT_ROOT else f" from {root}"
        return f"Built and installed {task}{where} on {serial} in {duration}s. Log: {log_path}"

    _build_failures += 1
    if _build_failures == 1:
        tail = "\n".join(_decode(log_path.read_bytes()).splitlines()[-BUILD_LOG_TAIL_LINES:])
        return f"Build failed (exit {returncode}). Log: {log_path}\n{tail}"
    return f"Build failed (exit {returncode}). Log: {log_path}\nStop: report this log path to the user."


async def _build_root(project_dir: str | None) -> Path:
    """The checkout to build: the project root, or one of its git worktrees.

    The server's root is fixed at startup, so a session that moved into a worktree
    names it here. Only checkouts git lists for the project are accepted, so the tool
    never runs a gradlew from anywhere else.
    """
    if not project_dir:
        return PROJECT_ROOT
    path = Path(project_dir).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path = path.resolve()
    if path == PROJECT_ROOT:
        return path
    try:
        returncode, stdout, _ = await _run_process(
            "git", ["-C", str(PROJECT_ROOT), "worktree", "list", "--porcelain"], DEFAULT_TIMEOUT
        )
    except OSError as e:
        raise ValueError(f"Cannot list the git worktrees of {PROJECT_ROOT}: {e}")
    worktrees = {
        Path(line.removeprefix("worktree ")).resolve()
        for line in _decode(stdout).splitlines()
        if line.startswith("worktree ")
    }
    if returncode != 0 or path not in worktrees:
        raise ValueError(
            f"Refused: project_dir {path} is not the project root ({PROJECT_ROOT}) "
            "or one of its git worktrees (git worktree list)."
        )
    return path


def _sdk_env(root: Path) -> dict[str, str]:
    """Env that tells Gradle where the SDK is when the checkout has no local.properties.

    local.properties (sdk.dir) is gitignored, so a fresh git worktree has none. Gradle then
    reads ANDROID_HOME; without it the build fails with "SDK location not found".
    """
    if (root / "local.properties").is_file() or os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"):
        return {}
    sdk_root = _default_sdk_root()
    if sdk_root and os.path.isdir(sdk_root):
        return {"ANDROID_HOME": sdk_root}
    raise ValueError(
        f"SDK location unknown: {root} has no local.properties and ANDROID_HOME is not set. "
        "Copy local.properties from the main checkout, or set ANDROID_HOME in the project's "
        ".claude/settings.local.json env (absolute path)."
    )


@mcp.tool()
@_returns_errors
async def stop_emulator(device: str | None = None) -> str:
    """Stop an emulator started by this server (never one started elsewhere)."""
    serial = await _resolve_device(device)
    if serial not in _spawned:
        raise ValueError(f"Refused: {serial} was not started by this server.")
    flow_log = await _stop_spawned(serial)
    _notify(f"Emulator {serial} stopped")
    return f"Stopped {serial}." + (f"\nFlow log: {flow_log}" if flow_log else "")


async def _stop_spawned(serial: str) -> Path | None:
    """Stop an emulator this server spawned and end its flow; returns the flow log or None."""
    proc = _spawned[serial][0]
    if serial in _talkback_on:
        # The setting lives in the AVD's userdata: without this, the next boot starts with TalkBack on.
        try:
            await _talkback_off_device(serial)
        except ValueError:
            pass
    try:
        await _run_adb(["-s", serial, "emu", "kill"])
    except ValueError:
        pass  # fall through to terminate()
    for _ in range(40):
        if proc.poll() is not None:
            break
        await asyncio.sleep(0.5)
    else:
        proc.terminate()
    del _spawned[serial]
    return await _end_trace(serial)


async def _stop_idle_headless() -> None:
    """Stop every headless emulator of this server once no tool call ran for IDLE_SHUTDOWN_MIN."""
    if _inflight or time.monotonic() - _last_activity < IDLE_SHUTDOWN_MIN * 60:
        return
    for serial, (_, headless, avd) in list(_spawned.items()):
        if not headless:
            continue
        flow_log = await _stop_spawned(serial)
        _notify(f"Headless {avd} ({serial}) stopped: idle")
        _pending_notes.append(
            f"Headless {avd} ({serial}) stopped after {IDLE_SHUTDOWN_MIN:g} min idle."
            + (f" Flow log: {flow_log}" if flow_log else "")
        )


def _has_headless() -> bool:
    _drop_exited_emulators()
    return any(headless for _, headless, _ in _spawned.values())


async def _idle_watchdog() -> None:
    """Runs while this server has a headless emulator; stops idle ones."""
    while _has_headless():
        await asyncio.sleep(IDLE_CHECK_S)
        await _stop_idle_headless()


def _start_idle_watchdog() -> None:
    global _watchdog_task
    if IDLE_SHUTDOWN_MIN > 0 and (_watchdog_task is None or _watchdog_task.done()):
        _watchdog_task = asyncio.create_task(_idle_watchdog())


async def _emulator_pid(serial: str) -> int:
    """PID of the qemu process listening on the emulator's console port (= serial number)."""
    port = serial.removeprefix("emulator-")
    _, stdout_bytes, _ = await _run_process(
        "lsof", ["-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], DEFAULT_TIMEOUT
    )
    pids = _decode(stdout_bytes).split()
    if not pids:
        raise ValueError(f"No process listens on port {port}.")
    _, comm_bytes, _ = await _run_process("ps", ["-p", pids[0], "-o", "comm="], DEFAULT_TIMEOUT)
    if "qemu" not in _decode(comm_bytes):
        raise ValueError(f"Refused: pid {pids[0]} on port {port} is not an emulator process.")
    return int(pids[0])


@mcp.tool()
@_returns_errors
async def kill_emulator(device: str, force: bool = False) -> str:
    """Shut down any running emulator, including ones not started by this server.

    ALWAYS ask the user for confirmation before calling this tool, every time. force=True
    sends SIGKILL to the emulator process: use it only when a normal kill left it running.
    """
    if not EMULATOR_SERIAL_RE.match(device):
        raise ValueError(f"'{device}' is not an emulator serial (must match ^emulator-\\d+$).")
    if force:
        try:
            os.kill(await _emulator_pid(device), signal.SIGKILL)
        except OSError as e:
            raise ValueError(f"could not kill {device}: {e}")
    else:
        returncode, _, stderr_bytes = await _run_adb(["-s", device, "emu", "kill"])
        _check(returncode, stderr_bytes, "adb emu kill")

    for _ in range(40):
        await asyncio.sleep(0.5)
        returncode, stdout_bytes, stderr_bytes = await _run_adb(["devices"])
        _check(returncode, stderr_bytes, "adb devices")
        if device not in re.findall(r"emulator-\d+", _decode(stdout_bytes)):
            break
    else:
        raise ValueError(
            f"{device} still up after 20 s" + ("." if force else "; retry with force=True.")
        )
    _drop_exited_emulators()
    _notify(f"Emulator {device} killed")
    flow_log = await _end_trace(device)
    return (
        f"Killed {device}" + (" (forced)." if force else ".")
        + (f"\nFlow log: {flow_log}" if flow_log else "")
    )


@mcp.tool()
@_returns_errors
async def device_info(device: str | None = None) -> str:
    """Report screen size, density, Android version and current package."""
    serial = await _resolve_device(device)
    width, height = await _get_screen_size(serial)
    rc_density, stdout_density, stderr_density = await _adb_shell(serial, ["wm", "density"])
    _check(rc_density, stderr_density, "wm density")
    rc_version, stdout_version, stderr_version = await _adb_shell(
        serial, ["getprop", "ro.build.version.release"]
    )
    _check(rc_version, stderr_version, "getprop")
    focus = await _current_activity(serial)

    return (
        f"Device: {serial}\n"
        f"Screen: {width}x{height}\n"
        f"Density: {_decode(stdout_density).strip()}\n"
        f"Android version: {_decode(stdout_version).strip()}\n"
        f"Current package: {_package_of(focus)}"
    )


# --------------------------------------------------------------------------
# Observe
# --------------------------------------------------------------------------

@mcp.tool()
@_returns_errors
async def get_state(
    device: str | None = None, mode: ScreenTextMode = "optimal"
) -> str:
    """Foreground package/activity, interactive elements and static text, in one call.

    One line per element: "label" id=… [checked] [selected] [disabled] desc="…" center=(x,y).
    `label` merges Compose child labels; an unlabelled button shows its nearest labelled
    ancestor as `in "…"` (display only, not matchable). `center` is in device pixels.
    Unlabelled layout containers come last. A final `Text:` line lists static text not
    already in a label. Modes apply to both lists:
    mode="optimal" (default): max 10 entries per list, lines cut at 80 chars with "…", so
    information may be missing. mode="full": max 20 entries per list, lines shown whole.
    Overflow ends with "+N more"; hidden elements stay tappable by selector.
    `Package:` is the package of the dumped screen; `Activity:` comes from window focus and
    is flagged when its package differs.
    """
    limits = SCREEN_TEXT_MODES.get(mode)
    if limits is None:
        raise ValueError(f"mode must be one of {sorted(SCREEN_TEXT_MODES)}.")
    serial = await _resolve_device(device)
    window_text = await _dumpsys_window(serial)
    activity = await _current_activity(serial, window_text)
    screen_state = _screen_state(window_text)
    all_nodes = _parse_ui_tree_nodes(await _dump_ui_tree(serial))
    nodes = sorted((n for n in all_nodes if _is_interactive(n)), key=_is_layout_noise)
    package = _screen_package(all_nodes, activity)
    activity_note = "" if package == _package_of(activity) else (
        " (window focus differs from screen package)"
    )

    lines = [
        f"Device: {serial}",
        f"Package: {package}",
        f"Activity: {activity}{activity_note}",
    ]
    if screen_state == "off":
        lines.append("Screen: off")
    elif screen_state == "locked":
        lines.append("Screen: locked (keyguard showing) — call unlock")
    lines += [
        "",
        f"{len(nodes)} interactive element(s):",
    ]
    max_entries, max_chars = limits
    lines.extend(f"- {_node_line(n, max_chars=max_chars)}" for n in nodes[:max_entries])
    if len(nodes) > max_entries:
        lines.append(f"- … (+{len(nodes) - max_entries} more)")
    screen_text = _screen_text(all_nodes, *limits)
    if screen_text:
        lines.extend(["", f"Text: {screen_text}"])
    return _truncate("\n".join(lines))


def _cut(text: str, max_chars: int | None) -> str:
    """Cut text to max_chars, ending in "…" when shortened; None keeps it whole."""
    if max_chars is None or len(text) <= max_chars:
        return text
    return text[:max_chars - 1] + "…"


def _screen_text(nodes: list[dict], max_entries: int, max_chars: int | None) -> str:
    """Static text in document order, skipping text already in an interactive label.

    Skips text merged into a label and text equal to a whole label; drops only consecutive
    duplicates. Joined with " · ", at most max_entries entries, each cut to max_chars
    (None: no cut).
    """
    labels = {_normalize(n.get("label", "")) for n in nodes if _is_interactive(n)}
    previous = None
    texts: list[str] = []
    for node in nodes:
        if _is_interactive(node) or node.get("_merged"):
            continue
        text = " ".join((node.get("text") or node.get("content-desc") or "").split())
        key = _normalize(text)
        if not key or key == previous or key in labels:
            continue
        previous = key
        texts.append(_cut(text, max_chars))
    extra = len(texts) - max_entries
    joined = " · ".join(texts[:max_entries])
    return f"{joined} · … (+{extra} more)" if extra > 0 else joined


async def _screenshot_impl(
    device: str | None,
    save_as: str | None,
    image_format: str,
    view_only: bool,
    scale: int,
    mask_sensitive: bool,
) -> list:
    """Shared capture path for screenshot / screenshot_masked."""
    if image_format not in SCREENSHOT_FORMATS:
        raise ValueError(f"Invalid format {image_format!r}; allowed: png, jpg.")
    if view_only and save_as is not None:
        raise ValueError("Pass either save_as or view_only=True, not both.")
    if not view_only and save_as is None:
        raise ValueError(
            "No file name: pass save_as (the caller names the file), "
            "or view_only=True for an inline view that saves nothing."
        )
    target = None if view_only else _validate_save_as(save_as, image_format)
    serial = await _resolve_device(device)

    # Inspect the hierarchy first so a credential on screen is known before pixels are returned.
    # If the dump fails the screen exposes no parseable nodes, so no region can be identified;
    # capture proceeds. Use screenshot_masked when in doubt about such a screen.
    regions: list[tuple[str, tuple[int, int, int, int]]] = []
    try:
        regions = _sensitive_regions(_parse_ui_tree_nodes(await _dump_ui_tree(serial)))
    except ValueError:
        pass

    if regions and not mask_sensitive:
        fields = ", ".join(sorted({label for label, _ in regions}))
        raise ValueError(
            f"Refused: {len(regions)} sensitive field(s) visible on screen ({fields}). "
            "These render as plain text and would leak through the image. "
            "Call screenshot_masked to capture with those regions blacked out."
        )

    png_bytes = await _capture_screenshot(serial)
    if regions:
        png_bytes = _mask_regions(png_bytes, regions)

    scale = max(1, min(4, scale))
    png_bytes, device_width, device_height = _downscale_png(png_bytes, scale)
    image_bytes = _encode_image(png_bytes, image_format)

    note = f"scale={scale} · device = image × {scale} · device {device_width}x{device_height}"
    if target is not None:
        with open(target, "wb") as f:
            f.write(image_bytes)
        note += f" · saved {target} (move it where it is needed)"
    return [Image(data=image_bytes, format="png" if image_format == "png" else "jpeg"), note]


@mcp.tool()
@_tracked
async def screenshot(
    device: str | None = None,
    save_as: str | None = None,
    format: str = "png",
    view_only: bool = False,
    scale: int = 2,
) -> list:
    """Screenshot, downscaled by integer `scale` (1-4, default 2).

    save_as (file name) saves to screenshots/<save_as>.<format> at the project root; refuses
    to overwrite. view_only=True returns an inline view and saves nothing. One of the two is
    required. format: png (default) or jpg. Returns the image plus a note with the scale and
    device size; device coords = image coords x scale. Refuses if a credential field is
    visible. Errors raise instead of returning a string.
    """
    return await _screenshot_impl(device, save_as, format, view_only, scale, mask_sensitive=False)


@mcp.tool()
@_tracked
async def screenshot_masked(
    device: str | None = None,
    save_as: str | None = None,
    format: str = "png",
    view_only: bool = False,
    scale: int = 2,
) -> list:
    """Screenshot with every credential field blacked out. Requires user approval.

    save_as, format, view_only and scale work as in screenshot. Credential fields are filled
    with opaque rectangles at full resolution before downscaling (unrecoverable, unlike blur).
    """
    return await _screenshot_impl(device, save_as, format, view_only, scale, mask_sensitive=True)


@mcp.tool()
@_returns_errors
async def ui_tree(
    device: str | None = None, interactive_only: bool = True, mode: ScreenTextMode = "optimal"
) -> str:
    """Dump the UI hierarchy: "label" id=… desc="…" class=… center=(x,y) per node.

    interactive_only=False also lists non-interactive nodes (own text only, no merged label).
    mode="optimal" (default) cuts labels at 80 chars with "…", so information may be missing;
    mode="full" shows them whole.
    """
    serial = await _resolve_device(device)
    activity = await _current_activity(serial)
    all_nodes = _parse_ui_tree_nodes(await _dump_ui_tree(serial))
    nodes = [n for n in all_nodes if _is_interactive(n)] if interactive_only else all_nodes
    if not nodes:
        return "No UI nodes found."

    lines = [f"Package: {_screen_package(all_nodes, activity)}", f"{len(nodes)} node(s):"]
    max_chars = SCREEN_TEXT_MODES[mode][1]
    lines.extend(f"- {_node_line(n, with_class=True, max_chars=max_chars)}" for n in nodes)
    return _truncate("\n".join(lines))


@mcp.tool()
@_returns_errors
async def current_activity(device: str | None = None) -> str:
    """Report the currently focused window/activity component."""
    serial = await _resolve_device(device)
    return await _current_activity(serial)


@mcp.tool()
@_returns_errors
async def notifications(device: str | None = None) -> str:
    """Dump the current notification shade state (dumpsys notification)."""
    serial = await _resolve_device(device)
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["dumpsys", "notification"])
    _check(returncode, stderr_bytes, "dumpsys notification")
    return _truncate(_decode(stdout_bytes))


@mcp.tool()
@_returns_errors
async def logcat(
    lines: int = 200,
    priority: str = "V",
    tag: str | list[str] | None = None,
    package: str | None = None,
    clear_first: bool = False,
    device: str | None = None,
) -> str:
    """Dump recent logcat output (never streams — always `-d`). Capped at 500 lines.

    tag: one tag or a list of tags (for example ["okhttp.OkHttpClient", "NAVIGATION_PATH"]);
    other tags silent. package: only that installed app's lines (by app uid).
    """
    serial = await _resolve_device(device)

    lines = max(1, min(500, lines))
    priority = priority.upper()
    if priority not in LOGCAT_PRIORITIES:
        raise ValueError(f"priority must be one of {sorted(LOGCAT_PRIORITIES)}.")

    if clear_first:
        rc, _, err = await _adb_shell(serial, ["logcat", "-c"])
        _check(rc, err, "logcat -c")

    tags = [tag] if isinstance(tag, str) else tag
    filterspec = _logcat_filterspec(tags, priority) if tags else [f"*:{priority}"]
    if package is not None:
        filterspec.insert(0, f"--uid={await _package_uid(serial, package)}")

    args = ["logcat", "-d", "-t", str(lines), "-v", "threadtime", *filterspec]
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, args)
    _check(returncode, stderr_bytes, "logcat")
    return _truncate(_decode(stdout_bytes))


@mcp.tool()
@_returns_errors
async def trace_flow(
    title: str,
    trace_dir: str,
    tags: list[str] | None = None,
    package: str | None = None,
    device: str | None = None,
) -> str:
    """Start recording the device logcat of one QA flow into trace_dir/logcat-<title>.log.

    trace_dir must be absolute, inside /tmp or the system temp dir. tags: record only these
    tags. package: record only that installed app's lines (by app uid, so an app restart keeps
    recording). Both unset records everything. Recording ends on trace_end, the next
    trace_flow, stop_emulator, kill_emulator or server exit. An existing file is never
    overwritten: a -2, -3, ... suffix is added.
    """
    base_dir = _validate_trace_dir(trace_dir)
    slug = _flow_slug(title)
    if not slug:
        raise ValueError("title must contain letters or digits.")
    serial = await _resolve_device(device)
    filters = _logcat_filterspec(tags) if tags else []
    if package is not None:
        filters.insert(0, f"--uid={await _package_uid(serial, package)}")
    await _end_trace(serial, grace_s=0)
    path = base_dir / f"logcat-{slug}.log"
    number = 2
    while path.exists():
        path = base_dir / f"logcat-{slug}-{number}.log"
        number += 1
    # Epoch seconds: adb joins args into one device shell line, so the value must hold no space.
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["date", "+%s"])
    _check(returncode, stderr_bytes, "date")
    start = f"{_decode(stdout_bytes).strip()}.000"
    try:
        with open(path, "wb") as out:
            proc = subprocess.Popen(
                [_resolve_adb(), "-s", serial, "logcat", "-v", "threadtime", "-T", start, *filters],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    except OSError as e:
        raise ValueError(f"could not start flow log: {e}")
    _traces[serial] = Trace(path, proc)
    _flow_logs.append(path)
    return str(path)


@mcp.tool()
@_returns_errors
async def trace_end(device: str | None = None) -> str:
    """End the live QA flow recording; returns the log path and size."""
    serial = await _resolve_device(device)
    path = await _end_trace(serial, grace_s=0)
    if path is None:
        raise ValueError(f"No live flow on {serial}.")
    return f"{path} ({path.stat().st_size} bytes)"


@mcp.tool()
@_returns_errors
async def trace_status() -> str:
    """List every flow log of this server: path, recording or finished, size."""
    if not _flow_logs:
        return "No flow logs."
    live = {trace.path for trace in _traces.values() if trace.proc.poll() is None}
    return "\n".join(
        f"{path} ({'recording' if path in live else 'finished'}; "
        f"{path.stat().st_size if path.exists() else 0} bytes)"
        for path in _flow_logs
    )


@mcp.tool()
@_returns_errors
async def trace_save(dest_dir: str, title: str | None = None) -> str:
    """Copy every flow log (or only the one matching `title`) to dest_dir, secrets masked as `***`.

    dest_dir must be absolute; it is created if missing and existing files there are never
    overwritten. Works on live and finished flows.
    """
    logs = _flow_logs_titled(title)
    if not logs:
        raise ValueError("No matching flow logs.")
    dest = Path(dest_dir)
    if not dest.is_absolute():
        raise ValueError("Refused: dest_dir must be an absolute path.")
    for path in logs:
        if (dest / path.name).exists():
            raise ValueError(f"Refused: {dest / path.name} already exists; refusing silent overwrite.")
    dest.mkdir(parents=True, exist_ok=True)
    masked = 0
    for path in logs:
        with open(path, encoding="utf-8", errors="replace") as source, \
                open(dest / path.name, "x", encoding="utf-8") as target:
            for line in source:
                clean, count = _mask_secrets(line)
                masked += count
                target.write(clean)
    return "Saved " + ", ".join(str(dest / path.name) for path in logs) + f"\nMasked values: {masked}"


@mcp.tool()
@_returns_errors
async def http_calls(source: str, slow_ms: int = 1500, marker_tags: list[str] | None = None) -> str:
    """Summarize the OkHttp calls of a flow: one line per call, then totals.

    source: a flow title (its latest log), or a .log/.txt (threadtime) or .logcat (Android
    Studio export) file in the project or temp dir. Needs the app's OkHttp
    HttpLoggingInterceptor (tag okhttp.OkHttpClient, or OkHttp before API 29).
    Call line: time METHOD path status ms size [SLOW over slow_ms]; status CANCELED is a call
    the client cancelled, counted apart from failed.
    marker_tags: tags (for example NAVIGATION_PATH) whose lines are shown between the calls.
    Headers and bodies are never shown.
    """
    markers = marker_tags or []
    _logcat_filterspec(markers)  # validates the tags
    entries = _read_log_entries(_resolve_http_source(source))
    return _truncate(_http_report(entries, _pair_http_calls(entries), slow_ms, markers))


@mcp.tool()
@_returns_errors
async def dumpsys(service: str, device: str | None = None) -> str:
    """Dump a fixed Android system service. Allowlisted bare service names only, no args."""
    service = service.strip().lower()
    if service not in DUMPSYS_ALLOWLIST:
        raise ValueError(f"'{service}' not in allowlist: {sorted(DUMPSYS_ALLOWLIST)}.")
    serial = await _resolve_device(device)
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["dumpsys", service])
    _check(returncode, stderr_bytes, f"dumpsys {service}")
    return _truncate(_decode(stdout_bytes))


# --------------------------------------------------------------------------
# Interact — tap/long_press are selector-first (fresh ui_tree, click center).
# --------------------------------------------------------------------------

@mcp.tool()
@_returns_errors
async def tap(
    resource_id: str | None = None,
    text: str | None = None,
    content_desc: str | None = None,
    x: int | None = None,
    y: int | None = None,
    package: str | None = None,
    device: str | None = None,
) -> str:
    """Tap a UI element by selector (takes its own UI dump) or raw x, y.

    Selectors match text, content-desc and merged label, normalized (Unicode, accents,
    whitespace, case): exact, then substring. resource_id matches exactly or by suffix after
    ':id/'. Exactly one hit is tapped; several hits or only fuzzy hits return candidates and
    tap nothing. `package` limits the match to one app. The result reports the target's pkg.
    x, y are device pixels; raw coordinates are not hit-tested and report no pkg.
    """
    serial = await _resolve_device(device)
    cx, cy, label, pkg = await _resolve_target(serial, resource_id, text, content_desc, x, y, package)
    returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "tap", str(cx), str(cy)])
    _check(returncode, stderr_bytes, "tap")
    return _bypass_note(serial, f"Tapped {label!r}{f' pkg={pkg}' if pkg else ''} at ({cx}, {cy}).")


@mcp.tool()
@_returns_errors
async def long_press(
    resource_id: str | None = None,
    text: str | None = None,
    content_desc: str | None = None,
    x: int | None = None,
    y: int | None = None,
    duration_ms: int = 800,
    package: str | None = None,
    device: str | None = None,
) -> str:
    """Long-press a UI element; same selector, `package` and coordinate rules as tap."""
    serial = await _resolve_device(device)
    cx, cy, label, pkg = await _resolve_target(serial, resource_id, text, content_desc, x, y, package)
    returncode, _, stderr_bytes = await _adb_shell(
        serial, ["input", "swipe", str(cx), str(cy), str(cx), str(cy), str(duration_ms)]
    )
    _check(returncode, stderr_bytes, "long_press")
    return _bypass_note(
        serial, f"Long-pressed {label!r}{f' pkg={pkg}' if pkg else ''} at ({cx}, {cy}) for {duration_ms}ms."
    )


@mcp.tool()
@_returns_errors
async def swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300, device: str | None = None) -> str:
    """Swipe from (x1, y1) to (x2, y2), in device pixels."""
    serial = await _resolve_device(device)
    returncode, _, stderr_bytes = await _adb_shell(
        serial, ["input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)]
    )
    _check(returncode, stderr_bytes, "swipe")
    return _bypass_note(serial, f"Swiped ({x1}, {y1}) -> ({x2}, {y2}) over {duration_ms}ms.")


@mcp.tool()
@_returns_errors
async def scroll(direction: str, amount: float = 0.6, device: str | None = None) -> str:
    """Scroll the screen up/down/left/right by a fraction (0.1-1.0) of the screen size."""
    direction = direction.lower()
    if direction not in SCROLL_DIRECTIONS:
        raise ValueError(f"direction must be one of {sorted(SCROLL_DIRECTIONS)}.")
    amount = max(0.1, min(1.0, amount))
    serial = await _resolve_device(device)
    width, height = await _get_screen_size(serial)

    cx, cy = width // 2, height // 2
    span_x = int(width * amount / 2)
    span_y = int(height * amount / 2)
    if direction == "down":
        x1, y1, x2, y2 = cx, cy + span_y, cx, cy - span_y
    elif direction == "up":
        x1, y1, x2, y2 = cx, cy - span_y, cx, cy + span_y
    elif direction == "left":
        x1, y1, x2, y2 = cx + span_x, cy, cx - span_x, cy
    else:  # right
        x1, y1, x2, y2 = cx - span_x, cy, cx + span_x, cy
    x1, x2 = max(0, min(width - 1, x1)), max(0, min(width - 1, x2))
    y1, y2 = max(0, min(height - 1, y1)), max(0, min(height - 1, y2))

    returncode, _, stderr_bytes = await _adb_shell(
        serial, ["input", "swipe", str(x1), str(y1), str(x2), str(y2), "300"]
    )
    _check(returncode, stderr_bytes, "scroll")
    return _bypass_note(serial, f"Scrolled {direction} by {amount:.1f}.")


@mcp.tool()
@_returns_errors
async def input_text(text: str, device: str | None = None) -> str:
    """Type text into the currently focused field. Spaces/special characters are preserved."""
    serial = await _resolve_device(device)
    quoted = shlex.quote(text)
    returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "text", quoted])
    _check(returncode, stderr_bytes, "input_text")
    return f"Typed {len(text)} character(s)."


@mcp.tool()
@_returns_errors
async def clear_text(device: str | None = None) -> str:
    """Clear the currently focused text field (move to end, then delete backward)."""
    serial = await _resolve_device(device)
    keys = ["KEYCODE_MOVE_END"] + ["KEYCODE_DEL"] * 60
    returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "keyevent", *keys])
    _check(returncode, stderr_bytes, "clear_text")
    return "Cleared focused text field."


@mcp.tool()
@_returns_errors
async def press_key(key: str, device: str | None = None) -> str:
    """Press a key by name (allowlisted). No numeric keycodes accepted."""
    keycode = PRESS_KEY_ALLOWLIST.get(key.upper())
    if keycode is None:
        raise ValueError(f"'{key}' not in allowlist: {sorted(PRESS_KEY_ALLOWLIST)}.")
    serial = await _resolve_device(device)
    returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "keyevent", keycode])
    _check(returncode, stderr_bytes, "press_key")
    return f"Pressed {key.upper()}."


# --------------------------------------------------------------------------
# TalkBack — settings toggle, gestures through the emulator console, state from logcat.
# --------------------------------------------------------------------------

def _without_talkback(services: str) -> str:
    """The enabled_accessibility_services value with TalkBack removed (others kept)."""
    kept = [s for s in services.strip().split(":") if s and s != "null" and s != TALKBACK_SERVICE]
    return ":".join(kept)


def _with_talkback(services: str) -> str:
    other = _without_talkback(services)
    return f"{other}:{TALKBACK_SERVICE}" if other else TALKBACK_SERVICE


def _talkback_off_commands(services: str) -> list[str]:
    """Shell command lines that turn TalkBack off and keep the other accessibility services."""
    rest = _without_talkback(services)
    if rest:
        return [f"settings put secure enabled_accessibility_services {shlex.quote(rest)}"]
    return [
        "settings put secure enabled_accessibility_services ''",
        "settings put secure accessibility_enabled 0",
    ]


def _bypass_note(serial: str, result: str) -> str:
    return f"{result}\n{TALKBACK_BYPASS_NOTE}" if serial in _talkback_on else result


_touch_ids = itertools.count(1)


def _touch_events(points: list[tuple[int, int]], width: int, height: int) -> list[str]:
    """One finger down at points[0], moved through the rest, then lifted, all in one batch.

    The console delivers a batch at once; TalkBack still recognises taps and swipes.
    """
    events = [f"{EV_ABS}:{ABS_MT_SLOT}:0", f"{EV_ABS}:{ABS_MT_TRACKING_ID}:{next(_touch_ids)}"]
    for i, (x, y) in enumerate(points):
        events.append(f"{EV_ABS}:{ABS_MT_POSITION_X}:{x * TOUCH_ABS_MAX // width}")
        events.append(f"{EV_ABS}:{ABS_MT_POSITION_Y}:{y * TOUCH_ABS_MAX // height}")
        if i == 0:
            events.append(f"{EV_ABS}:{ABS_MT_TOUCH_MAJOR}:50")
            events.append(f"{EV_ABS}:{ABS_MT_PRESSURE}:{TOUCH_PRESSURE}")
        events.append(EV_SYN)
    events += [f"{EV_ABS}:{ABS_MT_PRESSURE}:0", f"{EV_ABS}:{ABS_MT_TRACKING_ID}:-1", EV_SYN]
    return events


def _swipe_points(width: int, height: int, xs: list[float]) -> list[tuple[int, int]]:
    """Horizontal one-finger path through the given fractions of the width, at mid height."""
    return [(int(width * fx), height // 2) for fx in xs]


async def _emu_touch(serial: str, size: tuple[int, int], *strokes: list[tuple[int, int]]) -> None:
    """Send one or more strokes (each a finger down, moves, up) in a single console call."""
    width, height = size
    events = [e for points in strokes for e in _touch_events(points, width, height)]
    returncode, stdout_bytes, stderr_bytes = await _run_adb(["-s", serial, "emu", "event", "send", *events])
    _check(returncode, stderr_bytes, "emu event send")
    if "KO" in _decode(stdout_bytes):
        raise ValueError(f"emulator console refused the touch: {_decode(stdout_bytes).strip()}")


async def _accessibility_services(serial: str) -> str:
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(
        serial, ["settings", "get", "secure", "enabled_accessibility_services"]
    )
    _check(returncode, stderr_bytes, "settings get")
    return _decode(stdout_bytes).strip()


async def _talkback_on_device(serial: str) -> None:
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["pm", "list", "packages", TALKBACK_PACKAGE])
    _check(returncode, stderr_bytes, "pm list packages")
    if f"package:{TALKBACK_PACKAGE}" not in _decode(stdout_bytes).split():
        raise ValueError(
            "TalkBack (Android Accessibility Suite) is not installed on this emulator. "
            "Use an AVD with a Google APIs or Google Play image that ships it."
        )
    # The permission dialog is TalkBack's only first-run screen; granting first skips it.
    await _adb_shell(serial, ["pm", "grant", TALKBACK_PACKAGE, "android.permission.POST_NOTIFICATIONS"])
    services = _with_talkback(await _accessibility_services(serial))
    for line in (
        f"settings put secure enabled_accessibility_services {shlex.quote(services)}",
        "settings put secure accessibility_enabled 1",
    ):
        returncode, _, stderr_bytes = await _adb_shell(serial, [line])
        _check(returncode, stderr_bytes, "settings put")
    _talkback_on.add(serial)
    await _wait_talkback_bound(serial)


async def _wait_talkback_bound(serial: str) -> None:
    for _ in range(TALKBACK_BIND_POLLS):
        returncode, stdout_bytes, _ = await _adb_shell(serial, ["dumpsys", "accessibility"])
        bound = _decode(stdout_bytes).partition("Bound services:")[2].partition("}")[0]
        if "TalkBack" in bound:
            return
        await asyncio.sleep(TALKBACK_BIND_POLL_INTERVAL_S)
    raise ValueError("TalkBack is enabled in settings but its service is not running.")


async def _talkback_off_device(serial: str) -> None:
    services = await _accessibility_services(serial)
    for line in _talkback_off_commands(services):
        returncode, _, stderr_bytes = await _adb_shell(serial, [line])
        _check(returncode, stderr_bytes, "settings put")
    _talkback_on.discard(serial)


def _talkback_off_sync(serial: str) -> None:
    """Server-exit variant of _talkback_off_device (atexit cannot await)."""
    adb = _resolve_adb()
    get = subprocess.run(
        [adb, "-s", serial, "shell", "settings get secure enabled_accessibility_services"],
        capture_output=True, text=True, timeout=10,
    )
    for line in _talkback_off_commands(get.stdout):
        subprocess.run([adb, "-s", serial, "shell", line], capture_output=True, timeout=10)


def _talkback_state(log_text: str) -> str:
    """Last spoken text and focused node from TalkBack's verbose log."""
    spoken = focus = None
    for line in log_text.splitlines():
        if match := TALKBACK_SPOKEN_RE.search(line):
            spoken = match.group(1).strip()
        if TALKBACK_FOCUS_LINE_RE.search(line):
            focus = line
    if spoken is None and focus is None:
        return (
            "No TalkBack speech in logcat. TalkBack logs speech only at log level VERBOSE: "
            "turn TalkBack off, open TalkBack settings > Advanced settings > Developer settings > "
            "Log output level > Verbose (once per AVD), then turn it on again."
        )
    parts = [f"Spoken: {_mask_secrets(spoken)[0] if spoken else '(none)'}"]
    if focus:
        fields = [
            f"{name}={m.group(1).strip()}"
            for name, rx in (("bounds", TALKBACK_BOUNDS_RE), ("id", TALKBACK_VIEW_ID_RE),
                             ("class", TALKBACK_CLASS_RE))
            if (m := rx.search(focus)) and m.group(1).strip() != "null"
        ]
        parts.append(f"Focused: {' '.join(fields) or '(no node details)'}")
    return "\n".join(parts)


@mcp.tool()
@_returns_errors
async def talkback(
    action: TalkBackAction,
    resource_id: str | None = None,
    text: str | None = None,
    content_desc: str | None = None,
    x: int | None = None,
    y: int | None = None,
    package: str | None = None,
    device: str | None = None,
) -> str:
    """Drive the app with TalkBack (screen reader) on, through real TalkBack gestures.

    on/off: toggle TalkBack (other accessibility services are kept). focus: touch an element
    (tap's selector/x,y rules) so TalkBack focuses and reads it. next/previous: swipe right/left.
    activate: double tap (acts on the focused element). scroll_forward/scroll_back: one-finger
    scroll gestures. state: last spoken text and focused node (needs TalkBack log level Verbose).
    tap/swipe/scroll bypass TalkBack. Wait ~4 s after a screen change before focus.
    """
    serial = await _resolve_device(device)
    if action == "on":
        await _talkback_on_device(serial)
        return "TalkBack on."
    if action == "off":
        await _talkback_off_device(serial)
        return "TalkBack off."
    if action == "state":
        # `logcat -s talkback` matches nothing although the lines carry that tag: grep instead.
        returncode, stdout_bytes, stderr_bytes = await _adb_shell(
            serial,
            [f"logcat -d | grep -F -e 'ttsOutput=' -e 'AccessibilityFocused{{' | tail -n {TALKBACK_LOG_LINES}"],
        )
        _check(returncode, stderr_bytes, "logcat")
        return _talkback_state(_decode(stdout_bytes))
    if serial not in _talkback_on:
        if TALKBACK_SERVICE not in await _accessibility_services(serial):
            raise ValueError("TalkBack is off; call talkback(action='on') first.")
        _talkback_on.add(serial)
    size = width, height = await _get_screen_size(serial)
    if action == "focus":
        cx, cy, label, pkg = await _resolve_target(serial, resource_id, text, content_desc, x, y, package)
        if resource_id or text or content_desc:
            await asyncio.sleep(TALKBACK_RESTART_S)
            await _wait_talkback_bound(serial)
        await _emu_touch(serial, size, [(cx, cy)])
        return f"Touched {label!r}{f' pkg={pkg}' if pkg else ''} at ({cx}, {cy}) for TalkBack focus."
    if action == "activate":
        # Any position: TalkBack activates the focused element.
        spot = (width // 6, height // 6)
        await _emu_touch(serial, size, [spot], [spot])
        return "Double-tapped: TalkBack activated the focused element."
    gestures = {
        "next": [0.15, 0.3, 0.45, 0.6, 0.75],
        "previous": [0.75, 0.6, 0.45, 0.3, 0.15],
        "scroll_forward": [0.2, 0.35, 0.5, 0.65, 0.8, 0.65, 0.5, 0.35, 0.2],
        "scroll_back": [0.8, 0.65, 0.5, 0.35, 0.2, 0.35, 0.5, 0.65, 0.8],
    }
    await _emu_touch(serial, size, _swipe_points(width, height, gestures[action]))
    return f"TalkBack gesture {action} sent."


@mcp.tool()
@_returns_errors
async def unlock(pin: str | None = None, device: str | None = None) -> str:
    """Wake the screen and dismiss the keyguard; enters `pin` (digits only) if given."""
    if pin is not None and not PIN_RE.match(pin):
        raise ValueError("invalid pin (4-16 digits only).")
    serial = await _resolve_device(device)
    returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "keyevent", "KEYCODE_WAKEUP"])
    _check(returncode, stderr_bytes, "wake")
    returncode, _, stderr_bytes = await _adb_shell(serial, ["wm", "dismiss-keyguard"])
    _check(returncode, stderr_bytes, "dismiss-keyguard")
    if pin is not None:
        # Digits typed before the PIN bouncer finishes appearing are dropped.
        await asyncio.sleep(UNLOCK_BOUNCER_DELAY_S)
        returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "text", pin])
        _check(returncode, b"", "enter pin")
        returncode, _, stderr_bytes = await _adb_shell(serial, ["input", "keyevent", "KEYCODE_ENTER"])
        _check(returncode, stderr_bytes, "confirm pin")
    # The keyguard takes a moment to go away after ENTER: poll instead of reading once.
    for _ in range(UNLOCK_POLLS):
        if not _screen_state(await _dumpsys_window(serial)):
            return "Unlocked."
        await asyncio.sleep(UNLOCK_POLL_INTERVAL_S)
    raise ValueError("device still locked (keyguard showing): wrong or missing pin.")


@mcp.tool()
@_returns_errors
async def wait(seconds: float) -> str:
    """Sleep for up to 10 seconds (capped)."""
    seconds = max(0.0, min(10.0, seconds))
    await asyncio.sleep(seconds)
    return f"Waited {seconds}s."


@mcp.tool()
@_returns_errors
async def wait_for(
    text: str | None = None,
    resource_id: str | None = None,
    content_desc: str | None = None,
    package: str | None = None,
    gone: bool = False,
    timeout_s: float = 5.0,
    device: str | None = None,
) -> str:
    """Wait until an element matching the selector is on screen (gone=True: until none is).

    Same matching as tap (exact, then substring; fuzzy hits do not count), but any number of
    hits is fine. Polls fresh UI dumps for up to timeout_s (max 15); timeout_s=0 checks once.
    On timeout returns an error with the closest elements.
    """
    if not (resource_id or text or content_desc):
        raise ValueError("Provide a selector (resource_id/text/content_desc).")
    timeout_s = max(0.0, min(WAIT_FOR_MAX_S, timeout_s))
    serial = await _resolve_device(device)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while True:
        nodes = _parse_ui_tree_nodes(await _dump_ui_tree(serial))
        tier, hits = _find_candidates(nodes, resource_id, text, content_desc, package)
        found = tier in (1, 2)
        if found and not gone:
            return f"Found {len(hits)} match(es): {_node_line(hits[0], with_pkg=True)}"
        if gone and not found:
            return "Gone."
        if loop.time() >= deadline:
            break
        await asyncio.sleep(WAIT_FOR_POLL_S)
    selector = text or content_desc or resource_id
    head = f"{selector!r} still on screen" if gone else f"{selector!r} not found"
    closest = _candidate_lines(hits[:5]) or "(no elements)"
    raise ValueError(f"{head} after {timeout_s}s; closest:\n{closest}")


@mcp.tool()
@_returns_errors
async def network(
    airplane: bool | None = None,
    wifi: bool | None = None,
    data: bool | None = None,
    device: str | None = None,
) -> str:
    """Turn airplane mode, wifi and mobile data on/off, then report all three states.

    Omitted toggles are left as they are; no args only reports. Airplane is applied first.
    States come from global settings and can lag a second behind a toggle.
    """
    serial = await _resolve_device(device)
    wanted = {"airplane": airplane, "wifi": wifi, "data": data}
    for name, enabled in wanted.items():
        if enabled is None:
            continue
        argv, _ = NETWORK_TOGGLES[name]
        returncode, _, stderr_bytes = await _adb_shell(serial, [*argv, "enable" if enabled else "disable"])
        _check(returncode, stderr_bytes, f"{name} {'enable' if enabled else 'disable'}")
    states = []
    for name, (_, setting) in NETWORK_TOGGLES.items():
        returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["settings", "get", "global", setting])
        _check(returncode, stderr_bytes, f"read {setting}")
        states.append(f"{name}={'on' if _decode(stdout_bytes).strip() in NETWORK_ON_VALUES else 'off'}")
    return "Network: " + " ".join(states)


# --------------------------------------------------------------------------
# App lifecycle
# --------------------------------------------------------------------------

@mcp.tool()
@_returns_errors
async def list_app_activities(package: str, device: str | None = None) -> str:
    """List activity components declared in the given package (from dumpsys package)."""
    if not PACKAGE_RE.match(package):
        raise ValueError("invalid package name (letters, digits, '.', '_' only).")
    serial = await _resolve_device(device)
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, ["dumpsys", "package", package])
    _check(returncode, stderr_bytes, "dumpsys package")
    text = _decode(stdout_bytes)
    if "Unable to find package" in text or not text.strip():
        raise ValueError(f"package '{package}' not found on device.")

    pattern = re.compile(rf"{re.escape(package)}/([A-Za-z0-9_.$]+)")
    activities = sorted(set(pattern.findall(text)))
    if not activities:
        return f"No activities found for package '{package}'."
    lines = [f"{len(activities)} activit(y/ies) for {package}:"]
    lines.extend(f"  {package}/{a}" for a in activities)
    return _truncate("\n".join(lines))


@mcp.tool()
@_returns_errors
async def launch_app(package: str, device: str | None = None) -> str:
    """Launch a package's launcher activity (adb monkey, LAUNCHER category, 1 event)."""
    if not PACKAGE_RE.match(package):
        raise ValueError("invalid package name (letters, digits, '.', '_' only).")
    serial = await _resolve_device(device)
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(
        serial, ["monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"]
    )
    output = _decode(stdout_bytes) + _decode(stderr_bytes)
    if returncode != 0 or "No activities found" in output:
        message = f"could not launch '{package}' (exit {returncode}): {output.strip()}"
        if _screen_state(await _dumpsys_window(serial)):
            message += (
                " Device is locked/screen off: call unlock first "
                "(apps are not launchable before first unlock)."
            )
        raise ValueError(message)
    return f"Launched {package}."


@mcp.tool()
@_returns_errors
async def launch_activity(component: str, device: str | None = None, force_stop: bool = False) -> str:
    """Launch an explicit activity component ('package/.Activity'). force_stop discards app state."""
    if not COMPONENT_RE.match(component):
        raise ValueError("invalid component; expected 'package/.Activity' or 'package/package.Activity'.")
    serial = await _resolve_device(device)
    args = ["am", "start", "-S", "-n", component] if force_stop else ["am", "start", "-n", component]
    returncode, stdout_bytes, stderr_bytes = await _adb_shell(serial, args)
    output = _decode(stdout_bytes) + _decode(stderr_bytes)
    if returncode != 0 or "Error" in output:
        raise ValueError(f"could not launch '{component}': {output.strip()}")
    return f"Launched {component}" + (" (force-stopped first)." if force_stop else ".")


@mcp.tool()
@_returns_errors
async def stop_app(package: str, device: str | None = None) -> str:
    """Force-stop a package. Destructive: discards all in-memory app state."""
    if not PACKAGE_RE.match(package):
        raise ValueError("invalid package name (letters, digits, '.', '_' only).")
    serial = await _resolve_device(device)
    returncode, _, stderr_bytes = await _adb_shell(serial, ["am", "force-stop", package])
    _check(returncode, stderr_bytes, "force-stop")
    return f"Force-stopped {package}."


@mcp.tool()
@_returns_errors
async def uninstall_app(package: str, device: str | None = None) -> str:
    """Uninstall a package from the emulator. Destructive: deletes the app and all its data."""
    if not PACKAGE_RE.match(package):
        raise ValueError("invalid package name (letters, digits, '.', '_' only).")
    serial = await _resolve_device(device)
    returncode, stdout_bytes, stderr_bytes = await _run_adb(["-s", serial, "uninstall", package], timeout=60)
    output = (_decode(stdout_bytes) + _decode(stderr_bytes)).strip()
    if returncode != 0 or "Success" not in output:
        raise ValueError(f"could not uninstall '{package}' (exit {returncode}): {output}")
    return f"Uninstalled {package}."


# --------------------------------------------------------------------------
# Scripted steps — a batch of allowlisted tool calls, stops at the first failure.
# --------------------------------------------------------------------------

# Non-destructive actions only: no uninstall, build, emulator lifecycle, screenshots or trace.
STEP_ACTIONS = {
    fn.__name__: getattr(fn, "__wrapped__", fn)
    for fn in (
        tap, long_press, swipe, scroll, input_text, clear_text, press_key, wait, wait_for,
        network, launch_app, launch_activity, stop_app,
    )
}


def _bind_step(n: int, step: object) -> tuple[str, dict]:
    """Validate step n (1-based) against its action's signature: (action, kwargs)."""
    if not isinstance(step, dict):
        raise ValueError(f"step {n}: expected an object, got {type(step).__name__}.")
    kwargs = dict(step)
    action = kwargs.pop("action", None)
    if action not in STEP_ACTIONS:
        raise ValueError(f"step {n}: action must be one of {sorted(STEP_ACTIONS)}, got {action!r}.")
    if "device" in kwargs:
        raise ValueError(f"step {n}: 'device' is set once on run_steps, not per step.")
    try:
        inspect.signature(STEP_ACTIONS[action]).bind(**kwargs)
    except TypeError as e:
        raise ValueError(f"step {n} ({action}): invalid args: {e}.")
    return action, kwargs


@mcp.tool()
@_returns_errors
async def run_steps(steps: list[dict], device: str | None = None) -> str:
    """Run a scripted test: a list of actions in one call, stopping at the first failure.

    Each step is {"action": <tool name>, ...that tool's args}, without `device`. Actions: tap,
    long_press, swipe, scroll, input_text, clear_text, press_key, wait, wait_for, network,
    launch_app, launch_activity, stop_app.
    All steps are validated before any runs. Max 50 steps. Reports one line per step; on failure
    appends the get_state view of the screen. Example:
    [{"action": "launch_app", "package": "com.example"},
     {"action": "wait_for", "text": "Log in", "timeout_s": 10},
     {"action": "tap", "text": "Log in"},
     {"action": "wait_for", "text": "Welcome"}]
    """
    if not steps:
        raise ValueError("steps is empty.")
    if len(steps) > RUN_STEPS_MAX:
        raise ValueError(f"too many steps ({len(steps)}); max {RUN_STEPS_MAX}.")
    bound = [_bind_step(n, step) for n, step in enumerate(steps, 1)]
    serial = await _resolve_device(device)

    lines = []
    for n, (action, kwargs) in enumerate(bound, 1):
        fn = STEP_ACTIONS[action]
        if "device" in inspect.signature(fn).parameters:
            kwargs["device"] = serial
        try:
            result = await fn(**kwargs)
        except ValueError as e:
            lines += [
                f"{n} FAIL {action}: {e}",
                f"Stopped at step {n}/{len(bound)}.",
                "",
                "Screen at failure:",
                await get_state(device=serial),
            ]
            return _truncate("\n".join(lines))
        lines.append(f"{n} ok {action}: {result}")
    lines.append(f"All {len(bound)} step(s) passed.")
    return _truncate("\n".join(lines))


if __name__ == "__main__":
    # Turn SIGTERM into a normal exit so the atexit handler stops headless emulators.
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    mcp.run()
