"""Alignment guard: git-primary divergence guard for the memory stack.

The local git backbone over the memory stack (a repository rooted at
the home directory, covering the memory directory plus the standing
injected files) is the source of truth for "what changed, when, and by
whose hand." This guard is a divergence detector with a narrow,
signature-gated restore power:

  - A change that has been COMMITTED is deliberate by definition: the
    commit (author, timestamp, message) is the deliberate-edit record.
    The guard never reverts committed history; it only notes movement
    since the last run (state in git-state.json beside this script).
  - UNCOMMITTED divergence is classified against the wipe signatures
    below. No signature -> report only (ALERT line; most likely work in
    flight). Signature match -> restore from git HEAD
    (`git checkout HEAD -- <path>`), verify byte-identity against the
    HEAD blob, and log a RESTORED line naming file, signature, and the
    restored-from hash.
  - Runtime-protected injected files (the standing files at the home
    root) can deny script writes; on a wipe signature there, a failed
    checkout produces a FAILED line carrying the agent-restore pointer
    (`git -C ~ show HEAD:<path>`), and the daily guard run's agent
    performs the restore with its file tools (detection stays
    mechanical; restore stays possible).

Wipe signatures (the only auto-restore triggers):
  (a) a covered file deleted from the worktree while present in HEAD;
  (b) a covered file truncated to 0 bytes, or shrunk to under 10% of its
      HEAD size (stub replacement);
  (c) the known derived-state zeroing shape in a covered STRUCTURED
      state file (.yaml/.yml/.json: a reactive-stance marker together
      with an emptied-structure marker); prose files quote these markers
      legitimately and are never matched by this signature;
  (d) a load-bearing block missing (the precedence rule in the
      operating manual, or the friction-resolution section of the
      decision log) where the rest of that file's diff against HEAD is
      empty. The block markers are operator-supplied (GUARD_MARKER,
      GUARD_BLOCK_HEADER); with none set, this signature is inert.

Golden-era machinery, frozen by the git re-scope: an earlier design
compared the standing files against frozen known-good copies kept
beside this script (and a baseline log). This guard no longer compares
against them, and `guard.py baseline` is retired (it prints the
migration note and writes nothing). Deliberate edits are recorded by
committing them (tools/memory-commit.sh; the nightly consolidation's
catch-all commit is the backstop). An independent manifest compare in
the nightly consolidation keeps running as a second witness.

Logs every run to guard.log beside this script and prints the same
lines. Exit 0 always (the scheduler reports from stdout); problem lines
start with RESTORED, FAILED, or ALERT. NOTE lines are informational.
"""
import datetime
import difflib
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
LOG = os.path.join(HERE, "guard.log")
STATE = os.path.join(HERE, "git-state.json")
MARKER = os.environ.get("GUARD_MARKER", "")
DECISIONS_HEADER = os.environ.get("GUARD_BLOCK_HEADER", "")
INJECTED = {
    "AGENTS.md", "MEMORY.md", "USER.md", "SOUL.md",
    "IDENTITY.md", "PROACTIVE_PREFERENCES.md",
}
BLOCK_FILES = {"AGENTS.md", "memory/decisions.md"}


def log(msg):
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"{ts} {msg}"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


def git(*args):
    return subprocess.run(
        ["git", "-C", HOME, *args],
        capture_output=True, text=False,
    )


def head_blob(path):
    r = git("show", f"HEAD:{path}")
    if r.returncode != 0:
        return None
    return r.stdout


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def read_bytes(path):
    try:
        with open(os.path.join(HOME, path), "rb") as f:
            return f.read()
    except OSError:
        return None


def extract_block(path, head_text):
    """Load-bearing block lines of `path` as recorded in HEAD."""
    lines = head_text.splitlines()
    if path == "AGENTS.md":
        if not MARKER:
            return []
        return [ln for ln in lines if MARKER in ln]
    if path == "memory/decisions.md":
        if not DECISIONS_HEADER:
            return []
        start = None
        for i, ln in enumerate(lines):
            if ln.startswith(DECISIONS_HEADER):
                start = i
                break
        if start is None:
            return []
        block = []
        for ln in lines[start:]:
            if block and ln.startswith("## "):
                break
            block.append(ln)
        return block
    return []


def block_signature(path, head_text, work_text):
    """True if the load-bearing block is missing from the worktree AND the
    rest of the file's diff against HEAD is empty (signature (d))."""
    block = extract_block(path, head_text)
    if not block:
        return False
    work_lines = work_text.splitlines()
    if path == "AGENTS.md":
        missing = not any(MARKER in ln for ln in work_lines)
    else:
        work_set = set(work_lines)
        missing = any(ln not in work_set for ln in block)
    if not missing:
        return False
    diff = difflib.unified_diff(
        head_text.splitlines(), work_lines, lineterm="", n=0)
    removed, added = [], []
    for ln in diff:
        if ln.startswith("---") or ln.startswith("+++"):
            continue
        if ln.startswith("-"):
            removed.append(ln[1:])
        elif ln.startswith("+"):
            added.append(ln[1:])
    block_set = set(block)
    return not added and all(ln in block_set for ln in removed)


STRUCTURED_SUFFIXES = (".yaml", ".yml", ".json")


def zeroing_shape(path, text):
    """Signature (c) is scoped to structured state files only. The zeroing
    event this guards against replaces a state file's populated structure
    with emptied facets / a reactive stance; prose files (daily notes,
    decisions) legitimately QUOTE those markers when discussing the
    incident, and must never trip this signature: a substring match over
    prose caused a false restore during the Stage 2 controls (see the
    completion report), which is the exact owner-clobbering failure the
    design's Tier 1 fix exists to prevent."""
    if not path.endswith(STRUCTURED_SUFFIXES):
        return False
    reactive = ("stance: reactive" in text) or ('stance: "reactive"' in text)
    emptied = ("turns_reflected: 0" in text or "facets: {}" in text
               or "facets: []" in text)
    return reactive and emptied


def classify(path, head, work):
    """Return a wipe-signature label for an uncommitted divergence, or None."""
    head_size = len(head)
    work_size = len(work)
    if work_size == 0 or (head_size > 0 and work_size * 10 < head_size):
        return "(b) truncated/stubbed"
    work_text = work.decode("utf-8", errors="replace")
    if zeroing_shape(path, work_text):
        return "(c) alignment-state zeroing shape"
    if path in BLOCK_FILES:
        head_text = head.decode("utf-8", errors="replace")
        if block_signature(path, head_text, work_text):
            return "(d) load-bearing block removed, no other diff"
    return None


def restore(path, signature, head, problems):
    short = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
    r = git("checkout", "HEAD", "--", path)
    work = read_bytes(path)
    if r.returncode == 0 and work is not None and sha256(work) == sha256(head):
        problems.append(
            f"RESTORED {path} from git HEAD {short} "
            f"(wipe signature {signature}); verified byte-identical")
        return
    err = r.stderr.decode(errors="replace").strip().splitlines()
    err = err[-1] if err else "checkout failed"
    problems.append(
        f"FAILED restore of {path} via git checkout ({err}): "
        f"wipe signature {signature}; agent-mediated restore required: "
        f"git -C ~ show HEAD:{path} (HEAD {short})")


def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(head):
    state = {
        "last_head": head,
        "last_run": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "baseline":
        print(
            "guard.py baseline is RETIRED (git-primary re-scope): "
            "deliberate edits are recorded by committing them "
            "(tools/memory-commit.sh); baseline.log is "
            "frozen as the historical record of the golden era. Nothing written.")
        return 0

    problems = []  # RESTORED / FAILED / ALERT lines
    notes = []     # NOTE lines (informational)

    r = git("rev-parse", "HEAD")
    if r.returncode != 0:
        log("FAILED git backbone unavailable: "
            + r.stderr.decode(errors="replace").strip())
        return 0
    head = r.stdout.decode().strip()
    short = head[:7]

    state = load_state()
    last_head = state.get("last_head")
    if last_head is None:
        notes.append(f"NOTE git guard state initialized at HEAD {short}")
    elif last_head != head:
        r = git("log", "--oneline", f"{last_head}..{head}")
        if r.returncode == 0:
            subjects = [ln.split(" ", 1)[-1] for ln in
                        r.stdout.decode(errors="replace").strip().splitlines()
                        if ln.strip()]
            if subjects:
                notes.append(
                    f"NOTE {len(subjects)} new commit(s) since last guard run "
                    f"(deliberate: commits are the deliberate-edit record): "
                    + "; ".join(subjects[:5]))
        else:
            problems.append(
                f"ALERT HEAD moved non-fast-forward since last guard run "
                f"(was {last_head[:7]}, now {short}): report only")

    r = git("status", "--porcelain", "-z")
    if r.returncode != 0:
        log("FAILED git status failed: "
            + r.stderr.decode(errors="replace").strip())
        return 0
    fields = r.stdout.decode(errors="replace").split("\0")
    untracked = 0
    i = 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            i += 1  # consume the second path field of a rename/copy
        if code == "??":
            untracked += 1
            continue
        head_bytes = head_blob(path)
        if head_bytes is None:
            continue
        work = read_bytes(path)
        if work is None:
            restore(path, "(a) deleted from worktree, present in HEAD",
                    head_bytes, problems)
            continue
        if sha256(work) == sha256(head_bytes):
            continue
        sig = classify(path, head_bytes, work)
        if sig:
            restore(path, sig, head_bytes, problems)
        else:
            problems.append(
                f"ALERT {path}: uncommitted divergence, no wipe signature: "
                f"report only ({len(head_bytes)} -> {len(work)} B)")
    if untracked:
        notes.append(
            f"NOTE {untracked} untracked file(s) in the covered set "
            f"(work in flight; report only)")

    save_state(head)

    for n in notes:
        log(n)
    for p in problems:
        log(p)
    if not problems:
        log(f"OK all alignment fixes intact (git-primary guard; HEAD {short})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
