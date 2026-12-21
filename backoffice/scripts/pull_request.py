"""Pull request status, read from the host: GitHub through the `gh` CLI, Bitbucket Cloud through its REST API.

Statuses: draft, open, rc (changes requested), merged, declined (closed without a merge). The PR link lives in the
entry's pull-request.md; the last status read lives in the backlog column `pr_status`.

Bitbucket needs a token in the environment: BITBUCKET_TOKEN, sent as a Bearer token (workspace or repository access
token), or as Basic auth with BITBUCKET_USER (an Atlassian API token and its account email).
"""
import base64
import http.client
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

DOC = "pull-request.md"
FINAL = ("merged",)  # a closed GitHub PR can be reopened
TIMEOUT = 8
ATTEMPTS = 3  # Bitbucket reads: a truncated or dropped response is tried again
RETRY_DELAY = 1  # seconds between attempts
GITHUB = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
BITBUCKET = re.compile(r"https://bitbucket\.org/([\w.-]+)/([\w.-]+)/pull-requests/(\d+)")


class PrError(Exception):
    """The status could not be read; the message says why."""


def parse_url(text):
    """The first GitHub or Bitbucket PR URL in text, or None."""
    hits = [m for m in (GITHUB.search(text or ""), BITBUCKET.search(text or "")) if m]
    return min(hits, key=lambda m: m.start()).group(0) if hits else None


def url_of(folder):
    """The PR URL recorded in <folder>/pull-request.md, or None."""
    try:
        with open(os.path.join(folder, DOC), encoding="utf-8", errors="replace") as fh:
            return parse_url(fh.read())
    except OSError:
        return None


def status(url):
    """The PR status for url. Raises PrError."""
    if GITHUB.fullmatch(url):
        return _github(url)
    found = BITBUCKET.fullmatch(url)
    if found:
        return _bitbucket(*found.groups())
    raise PrError("not a GitHub or Bitbucket PR URL: %s" % url)


def _github(url):
    try:
        out = subprocess.run(["gh", "pr", "view", url, "--json", "state,isDraft,reviewDecision"],
                             capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as e:
        raise PrError("gh failed: %s" % e)
    if out.returncode != 0:
        raise PrError("gh failed: %s" % (out.stderr.strip().splitlines() or ["exit %d" % out.returncode])[-1])
    data = json.loads(out.stdout)
    if data.get("state") == "MERGED":
        return "merged"
    if data.get("state") == "CLOSED":
        return "declined"
    if data.get("isDraft"):
        return "draft"
    return "rc" if data.get("reviewDecision") == "CHANGES_REQUESTED" else "open"


def _bitbucket(workspace, repo, number):
    token = os.environ.get("BITBUCKET_TOKEN")
    if not token:
        raise PrError("BITBUCKET_TOKEN is not set")
    user = os.environ.get("BITBUCKET_USER")
    auth = ("Basic " + base64.b64encode(("%s:%s" % (user, token)).encode()).decode()) if user else "Bearer " + token
    request = urllib.request.Request(
        "https://api.bitbucket.org/2.0/repositories/%s/%s/pullrequests/%s" % (workspace, repo, number),
        headers={"Authorization": auth, "Accept": "application/json"})
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as e:
            raise PrError("Bitbucket answered HTTP %d" % e.code)
        except (http.client.HTTPException, ValueError, ConnectionError, urllib.error.URLError) as e:
            # Truncated body (bad JSON included), dropped or reset connection: often transient, so retried.
            transient = not isinstance(e, urllib.error.URLError) or isinstance(e.reason, ConnectionError)
            if not transient:
                raise PrError("Bitbucket request failed: %s" % e)
            if attempt == ATTEMPTS:
                raise PrError("Bitbucket request failed after %d attempts: %s" % (ATTEMPTS, e))
            time.sleep(RETRY_DELAY)
        except OSError as e:
            raise PrError("Bitbucket request failed: %s" % e)
    state = data.get("state")
    if state == "MERGED":
        return "merged"
    if state in ("DECLINED", "SUPERSEDED"):
        return "declined"
    if data.get("draft"):
        return "draft"
    if any(p.get("state") == "changes_requested" for p in data.get("participants") or []):
        return "rc"
    return "open"
