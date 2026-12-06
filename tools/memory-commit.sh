#!/bin/sh
# memory-commit.sh: commit any pending changes in the home memory-stack repo.
#
# The memory stack lives in a local git repository rooted at the home
# directory. A deny-all-then-allow .gitignore covers exactly the memory
# directory plus the handful of standing files injected into every
# session; everything else in the home directory is untracked.
#
# Wipe-signature tripwire: a catch-all commit must never silently
# commit a wipe of a guarded file and thereby make the wipe look
# deliberate. A guarded file that is deleted, shrunk by more than
# half against HEAD, or missing its load-bearing block aborts the
# commit with an alert instead. The only override is an explicit
# PRUNING-APPROVED tag in the message note, recorded in the commit
# message: an override is never silent.
#
# LOCAL ONLY: this script never adds a remote and never pushes or
# fetches. The covered tree contains sensitive material; locality is
# the control.
#
# Usage: memory-commit.sh [message note]
# Exits 0 quietly when the covered tree is clean; exits 1 on a
# tripwire abort.
# Set MEMORY_STACK_MARKER to a distinctive string from your own
# load-bearing precedence block to enable the block check on the
# operating manual; leave it unset to skip that one check.
set -eu
cd "$HOME"

GUARDED="AGENTS.md MEMORY.md USER.md SOUL.md IDENTITY.md PROACTIVE_PREFERENCES.md memory/invariants.md memory/authorizations.md"
MARKER="${MEMORY_STACK_MARKER:-}"
NOTE="$*"
OVERRIDE=0
case "$NOTE" in
  *PRUNING-APPROVED*) OVERRIDE=1 ;;
esac

VIOLATIONS=""
for p in $GUARDED; do
  if git cat-file -e "HEAD:$p" 2>/dev/null; then
    HS=$(git cat-file -s "HEAD:$p")
    if [ ! -f "$p" ]; then
      VIOLATIONS="$VIOLATIONS $p(deleted)"
      continue
    fi
    WS=$(wc -c < "$p")
    if [ "$HS" -gt 0 ] && [ $((WS * 2)) -lt "$HS" ]; then
      VIOLATIONS="$VIOLATIONS $p(shrunk $HS->$WS bytes)"
    fi
  fi
done
# Load-bearing block check on the operating manual, when a marker is set.
if [ -n "$MARKER" ] && git cat-file -e "HEAD:AGENTS.md" 2>/dev/null && [ -f AGENTS.md ]; then
  if ! git diff --quiet HEAD -- AGENTS.md 2>/dev/null; then
    if ! grep -q "$MARKER" AGENTS.md; then
      VIOLATIONS="$VIOLATIONS AGENTS.md(load-bearing-block-missing)"
    fi
  fi
fi

if [ -n "$VIOLATIONS" ] && [ "$OVERRIDE" -eq 0 ]; then
  echo "memory-commit: REFUSED: wipe-signature diff on guarded subset:$VIOLATIONS" >&2
  echo "memory-commit: nothing committed. If this is an approved pruning, re-run with PRUNING-APPROVED in the note." >&2
  exit 1
fi
if [ -n "$VIOLATIONS" ] && [ "$OVERRIDE" -eq 1 ]; then
  echo "memory-commit: WARNING: wipe-signature diff on guarded subset committed under PRUNING-APPROVED tag:$VIOLATIONS" >&2
fi

git add -A
if git diff --cached --quiet; then
  exit 0
fi
STAMP=$(date "+%Y-%m-%d %H:%M %Z")
MSG="memory-commit: $STAMP"
if [ $# -gt 0 ]; then
  MSG="$MSG - $*"
fi
git commit -q -m "$MSG"
echo "memory-commit: committed $(git rev-parse --short HEAD) ($MSG)"
