#!/bin/sh
# statusline-command.sh — multi-line dashboard for Claude Code
# Layout (branch and model are pills: colored text on white, glyph inverted):
#   ╭─ ⎇ <branch>          red: main/master; orange: release/*, hotfix/*;
#                          plain (no pill): bugfix/*, feature/*, featurette/*;
#                          sky blue: name contains "develop"; green: anything else
#        ⌂ <worktree>      after the branch, only in a linked worktree (not in
#                          the main checkout): worktree folder name
#   ├─ ✦ <model> [effort]  color by family: fable, opus, sonnet, haiku, else grey
#   ╰─ ✉ <name> [<ref>]  # <uuid>
#   (blank line)
#   [bar] <pct>% (<cur>k/<N>k tokens)  CACHE hit ↓<n>% write ↑<n>k
#   [bar] <pct>% used (resets at <HH:MM>)
#   EMU <n> windowed <n> headless (only while an emulator runs; only counts > 0)
# Tree rows without data are left out; the corners adapt to the rows shown.
#
# ✉ is the messaging address that ListAgents / SendMessage use:
#   <name>  the peer name (the address), read from the session registry
#           ~/.claude/sessions/<pid>.json (undocumented format; best effort).
#           Falls back to stdin .session_name when no registry entry matches.
#   <ref>   sha256("session:" + messagingSocketPath), first 6 hex chars, as
#           ListAgents prints it. Only disambiguates names; may change between
#           Claude Code versions.
# <uuid> (after #) is the first 8 chars of the session UUID (stdin .session_id; transcript
#   file name, `claude --resume` argument, background job ID). It changes
#           on /clear, when a session is moved to the background, and on
#           --fork-session. It is not an address.

input=$(cat)

# ── helpers ──────────────────────────────────────────────────────────────────

# print_bar_colored: print a 7-block bar for percentage $2 with filled blocks in color $1
# $1 = ANSI color escape (e.g. '\033[0;32m'), $2 = integer percentage 0-100
print_bar_colored() {
  color="$1"
  pct="$2"
  filled_count=$((pct * 7 / 100))
  empty_count=$((7 - filled_count))
  if [ "$filled_count" -gt 0 ]; then
    printf "${color}"
    i=0
    while [ "$i" -lt "$filled_count" ]; do
      printf '█'
      i=$((i + 1))
    done
    printf '\033[0m'
  fi
  if [ "$empty_count" -gt 0 ]; then
    printf '\033[90m'
    i=0
    while [ "$i" -lt "$empty_count" ]; do
      printf '░'
      i=$((i + 1))
    done
    printf '\033[0m'
  fi
}

# ── parse fields ──────────────────────────────────────────────────────────────

cwd=$(echo "$input" | jq -r '.cwd // .workspace.current_dir // ""')
wt_branch=$(echo "$input" | jq -r '.worktree.branch // empty')
if [ -n "$wt_branch" ]; then
  branch="$wt_branch"
else
  branch=$(git --no-optional-locks -C "$cwd" rev-parse --abbrev-ref HEAD 2>/dev/null)
fi

# Worktree folder name, only in a linked worktree: there the git dir differs
# from the common dir shared with the main checkout
worktree=""
git_dir=$(git --no-optional-locks -C "$cwd" rev-parse --path-format=absolute --git-dir 2>/dev/null)
git_common_dir=$(git --no-optional-locks -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
if [ "$git_dir" != "$git_common_dir" ]; then
  worktree=$(basename "$(git --no-optional-locks -C "$cwd" rev-parse --show-toplevel 2>/dev/null)")
fi

model_id=$(echo "$input" | jq -r '.model.id // empty')
effort=$(echo "$input" | jq -r '.effort.level // empty')

session_id=$(echo "$input" | jq -r '.session_id // empty')
session_name=$(echo "$input" | jq -r '.session_name // empty')

used_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty')
max_tokens=$(echo "$input" | jq -r '.context_window.max_tokens // .context_window.context_window_size // empty')
cur_tokens=$(echo "$input" | jq -r '.context_window.total_input_tokens // empty')

cache_hit_ratio=$(echo "$input" | jq -r '.prompt_cache.hit_ratio // empty')
cache_write_tokens=$(echo "$input" | jq -r '.prompt_cache.cache_write_tokens // empty')

rate_pct=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
rate_resets=$(echo "$input" | jq -r '.rate_limits.five_hour.resets_at // empty')

# ── TREE: BRANCH, SESSION, MODEL ──────────────────────────────────────────────

# --- MODEL content ---
if [ -n "$model_id" ]; then
  if [ -n "$effort" ]; then
    model_plain="${model_id} [${effort}]"
  else
    model_plain="${model_id}"
  fi
else
  model_plain=""
fi

# --- SESSION content (name, ref, uuid) ---
# Peer name and socket from the registry entry whose sessionId matches
peer_name=""
peer_sock=""
if [ -n "$session_id" ]; then
  peer=$(jq -r --arg sid "$session_id" \
    'select(.sessionId == $sid) | "\(.name // "")\t\(.messagingSocketPath // "")"' \
    "$HOME"/.claude/sessions/*.json 2>/dev/null | head -1)
  peer_name=$(printf '%s' "$peer" | cut -f1)
  peer_sock=$(printf '%s' "$peer" | cut -f2)
fi
[ -z "$peer_name" ] && peer_name="$session_name"

peer_ref=""
if [ -n "$peer_sock" ]; then
  peer_ref=$(printf 'session:%s' "$peer_sock" | shasum -a 256 2>/dev/null | cut -c1-6)
fi
short_id=$(printf '%s' "$session_id" | cut -c1-8)

# Collect the tree rows as positional parameters. Branch and model are "pills"
# in a 256-color COLOR (pill COLOR GLYPH TEXT): white glyph on COLOR, then COLOR
# text on white.
pill() {
  printf '\033[48;5;%s;38;5;231m %s \033[48;5;231;38;5;%sm %s \033[0m' "$1" "$2" "$1" "$3"
}
# Prefix rules come before *develop*, so feature/develop-x stays plain
case "$branch" in
  main|master)                         branch_color=124 ;;  # red: default branch
  release/*|hotfix/*)                  branch_color=130 ;;  # orange
  bugfix/*|feature/*|featurette/*)     branch_color=""  ;;  # no pill: work branch
  *develop*)                           branch_color=32  ;;  # sky blue
  *)                                   branch_color=28  ;;  # green
esac
case "$model_id" in
  *fable*)  model_color=90  ;;  # purple
  *opus*)   model_color=166 ;;  # orange
  *sonnet*) model_color=30  ;;  # teal
  *haiku*)  model_color=65  ;;  # sage green
  *)        model_color=238 ;;  # grey: unknown model
esac
set --
branch_row=""
worktree_fg="97"  # same text color as the branch
if [ -n "$branch_color" ]; then
  branch_row=$(pill "$branch_color" "⎇" "$branch")
  worktree_fg="38;5;${branch_color}"
elif [ -n "$branch" ]; then
  branch_row=$(printf '\033[0;97m⎇ %s\033[0m' "$branch")
fi
[ -n "$worktree" ] && branch_row="${branch_row}$(printf '  \033[0;36m⌂ \033[0;%sm%s\033[0m' "$worktree_fg" "$worktree")"
[ -n "$branch_row" ] && set -- "$@" "$branch_row"
[ -n "$model_plain" ] && set -- "$@" "$(pill "$model_color" "✦" "$model_plain")"
session_row=""
[ -n "$peer_name" ] && session_row=$(printf '\033[0;97m✉ %s\033[0m' "$peer_name")
[ -n "$peer_ref" ] && session_row="${session_row}$(printf ' \033[90m[%s]\033[0m' "$peer_ref")"
if [ -n "$short_id" ]; then
  [ -n "$session_row" ] && session_row="${session_row}  "
  session_row="${session_row}$(printf '\033[90m# %s\033[0m' "$short_id")"
fi
[ -n "$session_row" ] && set -- "$@" "$session_row"

# Print them with tree corners: ╭─ first, ├─ middle, ╰─ last (─── when alone)
tree_n=$#
tree_i=0
for tree_row in "$@"; do
  tree_i=$((tree_i + 1))
  if [ "$tree_n" -eq 1 ]; then
    corner='───'
  elif [ "$tree_i" -eq 1 ]; then
    corner='╭─'
  elif [ "$tree_i" -eq "$tree_n" ]; then
    corner='╰─'
  else
    corner='├─'
  fi
  printf '\033[90m%s\033[0m %s\n' "$corner" "$tree_row"
done
[ "$tree_n" -gt 0 ] && printf '\n'

# ── CONTEXT bar + optional CACHE ─────────────────────────────────────

# Determine context bar data
if [ -n "$used_pct" ]; then
  used_int=$(printf '%.0f' "$used_pct")
  if [ -n "$max_tokens" ]; then
    max_k=$(awk "BEGIN{printf \"%d\", int($max_tokens / 1000 + 0.5)}")
  else
    max_k="?"
  fi
  if [ -n "$cur_tokens" ]; then
    cur_k=$(awk "BEGIN{printf \"%d\", int($cur_tokens / 1000 + 0.5)}")
  else
    cur_k="?"
  fi
  if [ "$used_int" -ge 80 ]; then
    bar_color='\033[0;31m'
  elif [ "$used_int" -ge 50 ]; then
    bar_color='\033[0;33m'
  else
    bar_color='\033[0;32m'
  fi
fi

# Determine if cache section has data
# hit_ratio = cache read tokens / input tokens (0..1, null before the first request)
cache_plain=""
if [ -n "$cache_hit_ratio" ]; then
  hit_int=$(awk "BEGIN{printf \"%d\", $cache_hit_ratio * 100 + 0.5}")
  cache_plain="hit ↓${hit_int}%"
fi
if [ -n "$cache_write_tokens" ] && [ "$cache_write_tokens" -gt 0 ] 2>/dev/null; then
  cw_k=$(awk "BEGIN{printf \"%d\", int($cache_write_tokens / 1000 + 0.5)}")
  if [ -n "$cache_plain" ]; then
    cache_plain="${cache_plain} write ↑${cw_k}k"
  else
    cache_plain="write ↑${cw_k}k"
  fi
fi

# [bar] <pct>% (<cur>k/<N>k tokens)  CACHE <content>
line3=0
if [ -n "$used_pct" ]; then
  printf '\033[90m[\033[0m'
  print_bar_colored "$bar_color" "$used_int"
  printf '\033[90m]\033[0m'
  printf '\033[0;97m %s%% (%sk/%sk tokens)\033[0m' "$used_int" "$cur_k" "$max_k"
  line3=1
fi
if [ -n "$cache_plain" ]; then
  [ "$line3" -eq 1 ] && printf '  '
  printf '\033[1;97mCACHE\033[0m \033[0;33m%s\033[0m' "$cache_plain"
  line3=1
fi
[ "$line3" -eq 1 ] && printf '\n'

# ── 5H RATE ───────────────────────────────────────────────────────────

if [ -n "$rate_pct" ] && [ -n "$rate_resets" ]; then
  rate_int=$(printf '%.0f' "$rate_pct")
  reset_time=$(date -r "$rate_resets" +%H:%M 2>/dev/null)

  # bar color
  if [ "$rate_int" -ge 80 ]; then
    rate_bar_color='\033[0;31m'
  elif [ "$rate_int" -ge 50 ]; then
    rate_bar_color='\033[0;33m'
  else
    rate_bar_color='\033[0;32m'
  fi

  # [bar] <pct>% used (resets at <HH:MM>)
  printf '\033[90m[\033[0m'
  print_bar_colored "$rate_bar_color" "$rate_int"
  printf '\033[90m]\033[0m'

  printf '\033[0;97m %d%% used (resets at %s)\033[0m\n' \
    "$rate_int" "$reset_time"
fi

# ── EMU (only while an emulator runs) ─────────────────────────────────

# Count running Android emulators (qemu-system); headless ones carry -no-window
emu_procs=$(pgrep -fl qemu-system 2>/dev/null)
emu_headless=$(printf '%s\n' "$emu_procs" | grep -c -- -no-window)
emu_windowed=$(printf '%s\n' "$emu_procs" | grep qemu-system | grep -vc -- -no-window)
emu_plain=""
[ "$emu_windowed" -gt 0 ] && emu_plain="${emu_windowed} windowed"
if [ "$emu_headless" -gt 0 ]; then
  [ -n "$emu_plain" ] && emu_plain="${emu_plain} "
  emu_plain="${emu_plain}${emu_headless} headless"
fi
if [ -n "$emu_plain" ]; then
  printf '\033[1;97mEMU\033[0m \033[0;35m%s\033[0m\n' "$emu_plain"
fi
