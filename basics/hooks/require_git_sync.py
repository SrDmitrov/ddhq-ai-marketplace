#!/usr/bin/env python3
"""PreToolUse hook: require a fresh fetch and pull before a commit or a new branch.

Exit 2 => the tool call is denied and the message on stderr is shown to Claude.

Checked git invocations (parsed with block_git_write_ops' tokenizer):

  commit            git commit
  branch creation   git switch -c/-C/--create/--force-create, git checkout -b/-B,
                    git branch [--track|--no-track|-f|-c|-C ...] <name> [<start>]
                    (not list, delete, move or upstream forms)

Before one of them runs:

  1. A fetch must have run in the last FETCH_MAX_AGE seconds (FETCH_HEAD mtime).
  2. The branch involved must not be behind its remote counterpart:
     commit: the current branch; branch creation: the start point when it is a
     local branch, else the current branch. The remote counterpart is the
     upstream, or origin/<same name>.

A `git fetch` or `git pull` earlier in the same command, in the same repository
and chained to it by `&&` only (so it ran and succeeded), counts as done: a
fetch satisfies check 1, a pull satisfies both for the branch it ran on.
A `git switch` or `git checkout` earlier in the command moves the branch the
later checks see, so `git pull && git switch other && git commit ...` checks
`other`.
`git fetch && git pull --ff-only && git commit ...` passes; `git fetch && git
commit ...` still runs check 2 (on the refs as they are before the fetch, so a
branch behind now stays behind); `git fetch; git commit ...` and
`git -C ../other fetch && git commit ...` count no sync.

The hook fails open: no git, no repo, no `origin` remote, a detached HEAD or a
start point it cannot resolve are not reasons to block. It checks the
repository git itself would use: the hook's cwd plus the command's global
options (`-C <dir>`, `--git-dir`, `--work-tree`...).

Tests: python3 -m unittest test_require_git_sync (from this directory).
"""

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from block_git_write_ops import chained_segments, git_invocation, strip_heredocs, tokenize  # noqa: E402

FETCH_MAX_AGE = 15 * 60
SYNC_HINT = "Run `git fetch` and `git pull --ff-only` first."
# `git branch` options that still create a branch; any other option (list, delete, move, upstream...) does not.
BRANCH_CREATE_FLAGS = {"-t", "--track", "--no-track", "-f", "--force", "-q", "--quiet", "--recurse-submodules",
                       "--create-reflog", "--no-create-reflog"}
BRANCH_COPY_FLAGS = {"-c", "-C", "--copy"}  # git branch -c [<old>] <new>: the new branch starts at <old>


def git(repo, *args):
    """Run git in `repo`: the argument list that selects the repository (see target)."""
    r = subprocess.run(["git", *repo, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def creates_branch(subcmd, args):
    """Return (True, start_point or None) when the invocation creates a branch."""
    # `--` ends the options: every token after it is positional.
    end = args.index("--") if "--" in args else len(args)
    opts, rest = args[:end], args[end + 1:]
    flags = [a for a in opts if a.startswith("-")]
    # Split short-option clusters (`-fq` -> `-f`, `-q`) so they match the single flags below.
    flags = [g for f in flags for g in ([f] if f.startswith("--") else [f"-{c}" for c in f[1:]])]
    pos = [a for a in opts if not a.startswith("-")] + rest
    if subcmd == "switch" and any(f in ("-c", "-C", "--create", "--force-create")
                                  or f.startswith(("--create=", "--force-create=")) for f in flags):
        return True, pos[1] if len(pos) > 1 else None
    if subcmd == "checkout" and any(f in ("-b", "-B") for f in flags):
        return True, pos[1] if len(pos) > 1 else None
    if subcmd == "branch" and pos and all(f in BRANCH_CREATE_FLAGS or f in BRANCH_COPY_FLAGS
                                          or f.startswith("--track=") for f in flags):
        if any(f in BRANCH_COPY_FLAGS for f in flags):
            return True, pos[0] if len(pos) > 1 else None
        return True, pos[1] if len(pos) > 1 else None
    return False, None


def switched_to(repo, subcmd, args):
    """(True, branch) when the invocation moves HEAD to a branch, (True, None) when it detaches HEAD,
    (False, None) when it does not move HEAD (or may only restore files)."""
    if subcmd not in ("switch", "checkout"):
        return False, None
    if subcmd == "checkout" and "--" in args:  # `git checkout [<tree>] -- <paths>` restores files
        return False, None
    if any(a in ("--detach", "-d") for a in args):
        return True, None
    if "-" in args:  # the previous branch
        return True, git(repo, "rev-parse", "--abbrev-ref", "@{-1}")
    pos = [a for a in args if not a.startswith("-")]
    if not pos:
        return False, None
    if subcmd == "switch" or any(a in ("-b", "-B") for a in args):
        return True, pos[0]
    # `git checkout <name>` switches only when <name> is a local branch; else it may restore a file.
    if git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + pos[0]):
        return True, pos[0]
    return False, None


def target(cwd, global_opts):
    """Git arguments that select the invocation's repository: its global options (-C, --git-dir,
    --work-tree...) applied from cwd, so git resolves them exactly as the real command would."""
    return ["-C", cwd or ".", *global_opts]


def repo_key(repo):
    """Key that identifies the repository of `repo`, so a sync counts only for its own repository."""
    return git(repo, "rev-parse", "--absolute-git-dir") or tuple(repo)


def remote_of(repo, branch):
    """Upstream of a local branch, else origin/<branch> when it exists."""
    up = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", branch + "@{upstream}")
    if up:
        return up
    if git(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + branch):
        return "origin/" + branch
    return None


def problem(repo, branch, fetched=False, pulled=False):
    """Reason to block, or None. fetched/pulled: the command fetches this repository / pulls this branch first."""
    if git(repo, "rev-parse", "--is-inside-work-tree") != "true" or not git(repo, "remote", "get-url", "origin"):
        return None
    if pulled:
        return None
    if not fetched:
        fetch_head = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "FETCH_HEAD")
        try:
            age = time.time() - os.path.getmtime(fetch_head)
        except (TypeError, OSError):
            age = None
        if age is None or age > FETCH_MAX_AGE:
            return "no `git fetch` in the last %d minutes" % (FETCH_MAX_AGE // 60)
    if not branch or not git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch):
        return None
    remote = remote_of(repo, branch)
    behind = remote and git(repo, "rev-list", "--count", "%s..%s" % (branch, remote))
    if behind and behind != "0":
        return "%s is %s commit(s) behind %s" % (branch, behind, remote)
    return None


def check(command, cwd=""):
    """Return (reason, segment) for the first commit or branch creation that is not synced."""
    synced = {}  # repository -> branches pulled earlier in the command (empty: fetched only), chained by && up to here
    heads = {}  # repository -> branch an earlier switch or checkout in the command moved HEAD to (None: detached)
    for sep, seg in chained_segments(tokenize(strip_heredocs(command))):
        if sep.replace("\n", "") != "&&":  # `;`, `||`, `|`, `&`, a new line: what ran before may have failed
            synced.clear()
        inv = git_invocation(seg)
        if not inv or not inv[1]:
            continue
        global_opts, subcmd, args = inv
        repo = target(cwd, global_opts)
        key = repo_key(repo)

        def head():
            return heads[key] if key in heads else git(repo, "symbolic-ref", "--short", "-q", "HEAD")

        if subcmd == "fetch":
            synced.setdefault(key, set())
            continue
        if subcmd == "pull":
            synced.setdefault(key, set()).add(head())
            continue
        checked, start = (True, None) if subcmd == "commit" else creates_branch(subcmd, args)
        if checked:
            branch = start or head()
            pulled = synced.get(key)
            reason = problem(repo, branch, fetched=pulled is not None, pulled=bool(pulled) and branch in pulled)
            if reason:
                return reason, " ".join(seg)
        moved, name = switched_to(repo, subcmd, args)
        if moved:
            heads[key] = name
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    hit = check((data.get("tool_input") or {}).get("command", ""), data.get("cwd", ""))
    if not hit:
        return 0
    reason, segment = hit
    print("Blocked (rule: git-sync): %s\n%s: %s" % (segment, reason, SYNC_HINT), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
