#!/usr/bin/env python3
"""focus-close: the focus register's lifecycle helper.

The only creation and deletion path for focus blocks. Each lifecycle
transition is one durable commit to an append-only journal
(outcomes.jsonl, hash-chained commit markers); the live-block change
and the daily-note outcome line are idempotent projections of that
commit, re-appliable via `project` after a crash.

Subcommands: install, open, close, retire, scope-change, update, project,
reconcile, validate, event.

Stdlib only. Paths default to the live register/outcomes/notes and are
overridable (--register/--outcomes-dir/--notes-dir) for fixture sandboxes.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo(os.environ.get("MEMORY_STACK_TZ", "UTC"))
SCHEMA_VERSION = 1

FAMILIES = ["coding", "pc-browser", "scheduling-orders", "research",
            "summary", "writing", "judgment", "conversation",
            "publishing-ops", "delegation", "other"]
SIZE_CLASSES = ["one-line", "multi-step", "delegated-fleet"]
RISK_TIERS = ["R0", "R1", "R2", "R3"]
CHECKER_TIERS = ["mandatory", "spot", "none"]
CLOSED_STATUSES = ["completed", "failed", "abandoned", "superseded"]
VERIF_INDEP = ["independent-seat", "independent-world-route", "same-route", "self"]
EVENT_TYPES = ["correction_event", "false_completion_event", "escape_event",
               "canary_result"]

MARKER_RE = re.compile(
    r"<!--\s*focus-close:\s*task_id=(\S+)\s+contract_revision=(\d+)\s+commit=(\S+)\s*-->")
HEADING_ID_RE = re.compile(r"^##\s+(F-[A-Za-z0-9][A-Za-z0-9_\-]*)")
DONE_WHEN_RE = re.compile(r"Done[ -]when:\s*(.*)$")
OWNER_RE = re.compile(r"Owner:\s*(.+)$")
OPENED_RE = re.compile(r"Opened:\s*(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})")


class Refusal(Exception):
    """A rule refusal: no commit is written, exit code 2."""


def now_iso():
    return datetime.now(LOCAL_TZ).isoformat(timespec="seconds")


def now_stamp():
    return datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M %Z")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def done_when_hash(done_when_text, task_id):
    """Sha256 of the verbatim done_when text + task_id."""
    return sha256_text(done_when_text + task_id)


# ---------------------------------------------------------------- journal

def read_jsonl(path):
    """Return (header, [records]) for a journal file; missing file = empty."""
    header, records = None, []
    if not os.path.exists(path):
        return header, records
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("_header"):
                header = obj
            else:
                records.append(obj)
    return header, records


def last_commit_id(records):
    for rec in reversed(records):
        if rec.get("commit_id"):
            return rec["commit_id"]
    return "genesis"


def append_commit(path, record):
    """Append one hash-chained commit line, fsynced before returning."""
    _, records = read_jsonl(path)
    payload = json.dumps(record, sort_keys=True, ensure_ascii=False)
    commit_id = "cm-" + sha256_text(last_commit_id(records) + "|" + payload)[:16]
    record = dict(record)
    record["commit_id"] = commit_id
    line = json.dumps(record, sort_keys=True, ensure_ascii=False)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return commit_id


# ---------------------------------------------------------------- lock

class RegisterLock:
    """Serialized register access: lock file carrying owner + TTL.

    Acquisition is atomic (O_CREAT|O_EXCL). A live lock held by someone
    else is waited out (bounded) so concurrent operations on distinct
    blocks serialize instead of racing the register rewrite. A lock
    older than its TTL is stale: the takeover is journaled as a
    lock_recovered commit before the new holder proceeds.
    Release removes the lock file only if it is still ours (same
    acquired_epoch), so a holder whose lock was recovered as stale
    never deletes its successor's lock."""

    WAIT_SECONDS = 20

    def __init__(self, outcomes_dir, owner, ttl=120):
        self.path = os.path.join(outcomes_dir, ".focus-close.lock")
        self.journal_path = os.path.join(outcomes_dir, "outcomes.jsonl")
        self.owner = owner
        self.ttl = ttl
        self.held = False
        self.acquired_epoch = None

    def _read_lock(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                info = json.load(fh)
            age = (datetime.now(timezone.utc).timestamp()
                   - float(info["acquired_epoch"]))
            return info, age
        except Exception:
            return None, None

    def _remove_if_epoch(self, epoch):
        """Remove the lock file only if it is still the lock we read:
        with an epoch given, remove only on an exact epoch match (an
        unreadable file is left alone (ownership unprovable); with no
        epoch (the lock we read was itself unreadable), remove it."""
        try:
            if epoch is not None:
                info, _ = self._read_lock()
                if info is None or info.get("acquired_epoch") != epoch:
                    return
            os.remove(self.path)
        except FileNotFoundError:
            pass

    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = time.time() + self.WAIT_SECONDS
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                info, age = self._read_lock()
                if (info is not None and age is not None
                        and age <= info.get("ttl", self.ttl)):
                    if time.time() > deadline:
                        raise Refusal(
                            f"register locked by {info.get('owner')!r} "
                            f"({age:.0f}s old, TTL {info.get('ttl')}s): "
                            f"waited {self.WAIT_SECONDS}s; serialized access")
                    time.sleep(0.05)
                    continue
                # stale (or unreadable) lock: recover, journal the recovery
                append_commit(self.journal_path, {
                    "event": "lock_recovered",
                    "ts": now_iso(),
                    "stale_lock_owner": (info or {}).get("owner", "unreadable"),
                    "lock_age_seconds": (round(age, 1)
                                         if age is not None else None),
                    "lock_ttl_seconds": (info or {}).get("ttl", self.ttl),
                    "recovered_by": self.owner,
                })
                self._remove_if_epoch((info or {}).get("acquired_epoch"))
                continue
            self.acquired_epoch = datetime.now(timezone.utc).timestamp()
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"owner": self.owner,
                           "acquired_epoch": self.acquired_epoch,
                           "ttl": self.ttl}, fh)
                fh.flush()
                os.fsync(fh.fileno())
            self.held = True
            return

    def release(self):
        if self.held:
            self._remove_if_epoch(self.acquired_epoch)
        self.held = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


# ---------------------------------------------------------------- register

def parse_register(text):
    """Split register text into (preamble, [segments]).

    Each segment is a dict: heading line, raw text (exact slice, so other
    blocks survive rewrites byte-for-byte), task_id (marker > heading),
    marker revision/commit if present."""
    lines = text.splitlines(keepends=True)
    preamble_parts, segments, current = [], [], None
    for line in lines:
        if line.startswith("## "):
            if current is not None:
                segments.append(current)
            current = {"raw_parts": [line], "heading": line.rstrip("\n")}
        elif current is None:
            preamble_parts.append(line)
        else:
            current["raw_parts"].append(line)
    if current is not None:
        segments.append(current)
    for seg in segments:
        seg["raw"] = "".join(seg.pop("raw_parts"))
        marker = MARKER_RE.search(seg["raw"])
        heading = HEADING_ID_RE.match(seg["heading"])
        if marker:
            seg["task_id"] = marker.group(1)
            seg["marker_revision"] = int(marker.group(2))
            seg["marker_commit"] = marker.group(3)
        elif heading:
            seg["task_id"] = heading.group(1)
            seg["marker_revision"] = None
            seg["marker_commit"] = None
        else:
            seg["task_id"] = None
            seg["marker_revision"] = None
            seg["marker_commit"] = None
    return "".join(preamble_parts), segments


def render_register(preamble, segments):
    return preamble + "".join(seg["raw"] for seg in segments)


def atomic_write(path, text):
    """Snapshot-safe write: temp file in the same dir + rename."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".fc-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def extract_done_when(seg_raw):
    """Verbatim Done-when text: remainder of the first line carrying one."""
    for line in seg_raw.splitlines():
        match = DONE_WHEN_RE.search(line)
        if match and match.group(1).strip():
            return match.group(1).strip(), "block"
    return None, None


def extract_field(seg_raw, regex):
    for line in seg_raw.splitlines():
        match = regex.search(line)
        if match:
            return match.group(1).strip()
    return None


# ---------------------------------------------------------------- journal state

class Journal:
    def __init__(self, outcomes_dir):
        self.dir = outcomes_dir
        self.outcomes_path = os.path.join(outcomes_dir, "outcomes.jsonl")
        self.events_path = os.path.join(outcomes_dir, "events.jsonl")
        self.contracts_dir = os.path.join(outcomes_dir, "contracts")
        self.reload()

    def reload(self):
        _, self.records = read_jsonl(self.outcomes_path)
        self.opened = {}
        self.terminal = {}
        self.revisions = {}
        for rec in self.records:
            tid = rec.get("task_id")
            if rec.get("event") == "task_opened":
                self.opened[tid] = rec
                self.revisions[tid] = rec.get("contract_revision", 1)
            elif rec.get("event") == "contract_revised":
                self.revisions[tid] = rec.get("contract_revision")
            elif rec.get("event") == "task_closed":
                self.terminal[tid] = rec

    def current_revision(self, task_id):
        return self.revisions.get(task_id, 1)

    def contract_path(self, task_id, revision=None):
        if revision is None or revision == 1:
            return os.path.join(self.contracts_dir, f"{task_id}.md")
        return os.path.join(self.contracts_dir, f"{task_id}.r{revision}.md")

    def current_hash(self, task_id):
        """Recompute done_when_hash from the retained contract-store copy."""
        path = self.contract_path(task_id, self.current_revision(task_id))
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if text.endswith("\n"):
            text = text[:-1]
        return done_when_hash(text, task_id)


# ---------------------------------------------------------------- projections

def outcome_line(record):
    return (f"- [focus-close {record['commit_id']}] {record['task_id']} · "
            f"{record['title']}: closed: {record['closed_status']} "
            f"(verified: {str(record['verified']).lower()})")


def project_close(record, register_path, notes_dir):
    """Idempotent projections of a task_closed commit: block removal +
    daily-note outcome line. Each carries the commit ID, so re-projection
    sees it was already applied."""
    changed = []
    if os.path.exists(register_path):
        with open(register_path, encoding="utf-8") as fh:
            preamble, segments = parse_register(fh.read())
        kept = [s for s in segments if s["task_id"] != record["task_id"]]
        if len(kept) != len(segments):
            atomic_write(register_path, render_register(preamble, kept))
            changed.append("register block removed")
    note_name = record["closed"][:10] + ".md"
    note_path = os.path.join(notes_dir, note_name)
    line = outcome_line(record)
    existing = ""
    if os.path.exists(note_path):
        with open(note_path, encoding="utf-8") as fh:
            existing = fh.read()
    if record["commit_id"] not in existing:
        with open(note_path, "a", encoding="utf-8") as fh:
            if existing and not existing.endswith("\n"):
                fh.write("\n")
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        changed.append("daily-note outcome line appended")
    return changed


def project_open(record, block_text, register_path):
    """Idempotent projection of a task_opened commit: block present."""
    existing = ""
    if os.path.exists(register_path):
        with open(register_path, encoding="utf-8") as fh:
            existing = fh.read()
    _, segments = parse_register(existing)
    if any(s["task_id"] == record["task_id"] for s in segments):
        return []
    with open(register_path, "a", encoding="utf-8") as fh:
        if existing and not existing.endswith("\n"):
            fh.write("\n")
        if existing and not existing.endswith("\n\n"):
            fh.write("\n")
        fh.write(block_text)
        fh.flush()
        os.fsync(fh.fileno())
    return ["register block appended"]


def build_block_text(record):
    return (f"## {record['task_id']} · {record['title']}\n"
            f"<!-- focus-close: task_id={record['task_id']} "
            f"contract_revision={record['contract_revision']} "
            f"commit={record['commit_id']} -->\n"
            f"- Owner: {record['owner']}\n"
            f"- Opened: {now_stamp()}\n"
            f"- Done when: {record['_done_when_text']}\n"
            f"- Step: registered via focus-close helper\n"
            f"- State: planned\n"
            f"- Next: (set by owner)\n"
            f"- Updated: {now_stamp()}\n")


# ---------------------------------------------------------------- commands

def require_owner_match(journal, task_id, owner):
    opened = journal.opened.get(task_id)
    if opened is None:
        raise Refusal(f"{task_id}: no task_opened in journal: unknown task")
    if task_id in journal.terminal:
        raise Refusal(f"{task_id}: already closed (duplicate close refused; "
                      f"terminal commit {journal.terminal[task_id]['commit_id']})")
    if opened.get("owner") != owner:
        raise Refusal(f"{task_id}: owner mismatch: journal owner is "
                      f"{opened.get('owner')!r}, caller is {owner!r} "
                      f"(ownership moves only by explicit handoff)")
    return opened


def check_revision(journal, register_path, task_id, expect_revision):
    current = journal.current_revision(task_id)
    if expect_revision is not None and expect_revision != current:
        raise Refusal(f"{task_id}: contract revision mismatch: caller expected "
                      f"r{expect_revision}, journal is at r{current}")
    if os.path.exists(register_path):
        with open(register_path, encoding="utf-8") as fh:
            _, segments = parse_register(fh.read())
        for seg in segments:
            if seg["task_id"] == task_id and seg["marker_revision"] is not None \
                    and seg["marker_revision"] != current:
                raise Refusal(f"{task_id}: register marker revision "
                              f"r{seg['marker_revision']} != journal r{current} "
                              f": register and journal have diverged")
    return current


def cmd_install(args):
    journal = Journal(args.outcomes_dir)
    with open(args.register, encoding="utf-8") as fh:
        register_text = fh.read()
    before = sha256_text(register_text)
    _, segments = parse_register(register_text)
    installed, skipped = [], []
    with RegisterLock(args.outcomes_dir, "install"):
        journal.reload()
        for seg in segments:
            tid = seg["task_id"]
            if tid is None:
                skipped.append({"heading": seg["heading"], "reason": "no F-id in heading"})
                continue
            if tid in journal.opened:
                skipped.append({"task_id": tid, "reason": "already opened"})
                continue
            done_when, source = extract_done_when(seg["raw"])
            if done_when is None:
                body = seg["raw"].split("\n", 1)[1] if "\n" in seg["raw"] else ""
                done_when, source = body.strip(), "block-body-fallback"
            owner = extract_field(seg["raw"], OWNER_RE) or "unknown"
            opened_iso = now_iso()
            match = OPENED_RE.search(seg["raw"])
            opened_source = "install"
            if match:
                try:
                    dt = datetime.strptime(
                        f"{match.group(1)} {match.group(2)}", "%Y-%m-%d %H:%M")
                    opened_iso = dt.replace(tzinfo=LOCAL_TZ).isoformat(timespec="seconds")
                    opened_source = "block"
                except ValueError:
                    pass
            title = seg["heading"].lstrip("# ").strip()
            title = re.sub(r"^F-[A-Za-z0-9_\-]+\s*[\u00b7\u2014-]\s*", "", title)
            record = {
                "event": "task_opened", "ts": now_iso(), "task_id": tid,
                "contract_revision": 1, "opened": opened_iso,
                "opened_source": opened_source, "title": title, "owner": owner,
                "family": "other", "size_class": "multi-step",
                "risk_tier": "R0", "checker_tier": "none",
                "mechanism": None, "opportunity_id": None,
                "delegated_run_id": None, "source_ref": None,
                "done_when_ref": f"outcomes/contracts/{tid}.md",
                "done_when_hash": done_when_hash(done_when, tid),
                "inherited": True, "prior_exposure": "unknown",
                "done_when_source": source,
            }
            os.makedirs(journal.contracts_dir, exist_ok=True)
            with open(journal.contract_path(tid), "w", encoding="utf-8") as fh:
                fh.write(done_when + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            commit_id = append_commit(journal.outcomes_path, record)
            installed.append({"task_id": tid, "commit_id": commit_id,
                              "done_when_source": source})
            journal.reload()
    with open(args.register, encoding="utf-8") as fh:
        after = sha256_text(fh.read())
    print(json.dumps({
        "installed": installed, "skipped": skipped,
        "register_sha256_before": before, "register_sha256_after": after,
        "register_modified": before != after,
    }, indent=2, ensure_ascii=False))
    return 0


def cmd_open(args):
    if args.family not in FAMILIES:
        raise Refusal(f"family {args.family!r} not in {FAMILIES}")
    if args.size_class not in SIZE_CLASSES:
        raise Refusal(f"size_class {args.size_class!r} not in {SIZE_CLASSES}")
    if args.risk_tier not in RISK_TIERS:
        raise Refusal(f"risk_tier {args.risk_tier!r} not in {RISK_TIERS}")
    if args.checker_tier not in CHECKER_TIERS:
        raise Refusal(f"checker_tier {args.checker_tier!r} not in {CHECKER_TIERS}")
    journal = Journal(args.outcomes_dir)
    task_id = args.id
    if task_id is None:
        slug = re.sub(r"[^A-Za-z0-9]+", "-", args.title).strip("-")[:40]
        task_id = f"F-{slug}-{sha256_text(args.title + now_iso())[:6]}"
    with RegisterLock(args.outcomes_dir, args.owner):
        journal.reload()
        if task_id in journal.opened:
            raise Refusal(f"{task_id}: already opened: task_ids are never reused")
        if os.path.exists(args.register):
            with open(args.register, encoding="utf-8") as fh:
                _, segments = parse_register(fh.read())
            if any(s["task_id"] == task_id for s in segments):
                raise Refusal(f"{task_id}: a live block with this ID already exists")
        record = {
            "event": "task_opened", "ts": now_iso(), "task_id": task_id,
            "contract_revision": 1, "opened": now_iso(), "title": args.title,
            "owner": args.owner, "family": args.family,
            "size_class": args.size_class, "risk_tier": args.risk_tier,
            "checker_tier": args.checker_tier, "mechanism": args.mechanism,
            "opportunity_id": args.opportunity_id,
            "delegated_run_id": args.delegated_run_id, "source_ref": args.source_ref,
            "done_when_ref": f"outcomes/contracts/{task_id}.md",
            "done_when_hash": done_when_hash(args.done_when, task_id),
            "inherited": False, "prior_exposure": None,
            "done_when_source": "block",
            "_done_when_text": args.done_when,
        }
        os.makedirs(journal.contracts_dir, exist_ok=True)
        with open(journal.contract_path(task_id), "w", encoding="utf-8") as fh:
            fh.write(args.done_when + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        commit_id = append_commit(journal.outcomes_path, record)
        record["commit_id"] = commit_id
        changed = project_open(record, build_block_text(record), args.register)
    print(json.dumps({"task_id": task_id, "commit_id": commit_id,
                      "projections": changed}, indent=2))
    return 0


def _close_record(args, journal, opened, status):
    revision = journal.current_revision(args.task_id)
    stored_hash = journal.current_hash(args.task_id)
    journal_hash = None
    for rec in reversed(journal.records):
        if rec.get("task_id") == args.task_id and "done_when_hash" in rec \
                and rec.get("event") in ("task_opened", "contract_revised"):
            journal_hash = rec["done_when_hash"]
            break
    hash_verified = stored_hash is not None and stored_hash == journal_hash
    risk = opened.get("risk_tier", "R0")
    if status in ("completed", "failed") and risk != "R0":
        if not args.done_when_hash:
            raise Refusal(f"{args.task_id}: R1+ close requires --done-when-hash "
                          f"(missing hash: close refused; the hash is required)")
        if args.done_when_hash != stored_hash:
            raise Refusal(f"{args.task_id}: done_when_hash mismatch: caller "
                          f"{args.done_when_hash}, contract store {stored_hash} "
                          f"(close refused)")
        if not hash_verified:
            raise Refusal(f"{args.task_id}: contract store diverges from the "
                          f"journal hash (store {stored_hash}, journal "
                          f"{journal_hash}): close refused")
    verified = bool(args.verified) and status not in ("abandoned", "superseded")
    return {
        "event": "task_closed", "ts": now_iso(), "task_id": args.task_id,
        "contract_revision": revision, "opened": opened.get("opened"),
        "closed": now_iso(), "title": opened.get("title"),
        "family": opened.get("family"), "size_class": opened.get("size_class"),
        "mechanism": opened.get("mechanism"),
        "opportunity_id": opened.get("opportunity_id"),
        "delegated_run_id": opened.get("delegated_run_id"),
        "source_ref": opened.get("source_ref"),
        "done_when_ref": opened.get("done_when_ref"),
        "done_when_hash": stored_hash, "risk_tier": risk,
        "checker_tier": opened.get("checker_tier"),
        "closed_status": status,
        "verification_independence": args.verification_independence,
        "verified": verified, "done_when_hash_verified": hash_verified,
        "verification_route": args.verification_route,
        "layers_fired": args.layers_fired or ["0"],
        "skills_invoked": args.skills_invoked or [],
        "cost": {"agent_minutes_est": args.agent_minutes,
                 "checker_minutes_est": args.checker_minutes,
                 "principal_minutes": args.principal_minutes},
        "evidence": args.evidence or [],
    }


def cmd_close(args):
    if args.verification_independence not in VERIF_INDEP:
        raise Refusal(f"verification_independence {args.verification_independence!r} invalid")
    if (args.verified and args.status not in ("abandoned", "superseded")
            and not args.evidence):
        raise Refusal("verified close requires at least one --evidence item "
                      "(2026-12-06: two scheduled closes recorded "
                      "verified=true with empty evidence)")
    journal = Journal(args.outcomes_dir)
    with RegisterLock(args.outcomes_dir, args.owner):
        journal.reload()
        opened = require_owner_match(journal, args.task_id, args.owner)
        check_revision(journal, args.register, args.task_id, args.expect_revision)
        record = _close_record(args, journal, opened, args.status)
        if args.authority:
            record["authority"] = args.authority
        if args.reason:
            record["reason"] = args.reason
        commit_id = append_commit(journal.outcomes_path, record)
        record["commit_id"] = commit_id
        changed = []
        if not args.commit_only:
            changed = project_close(record, args.register, args.notes_dir)
    print(json.dumps({"task_id": args.task_id, "commit_id": commit_id,
                      "closed_status": args.status, "projections": changed},
                     indent=2))
    return 0


def cmd_scope_change(args):
    journal = Journal(args.outcomes_dir)
    with RegisterLock(args.outcomes_dir, args.owner):
        journal.reload()
        opened = require_owner_match(journal, args.task_id, args.owner)
        current = check_revision(journal, args.register, args.task_id,
                                 args.expect_revision)
        new_revision = current + 1
        new_path = journal.contract_path(args.task_id, new_revision)
        with open(new_path, "w", encoding="utf-8") as fh:
            fh.write(args.done_when + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        record = {
            "event": "contract_revised", "ts": now_iso(),
            "task_id": args.task_id, "contract_revision": new_revision,
            "previous_revision": current,
            "authorizing_request": args.authorizing_request,
            "done_when_ref": f"outcomes/contracts/{args.task_id}.r{new_revision}.md",
            "done_when_hash": done_when_hash(args.done_when, args.task_id),
            "changed_by": args.owner,
        }
        commit_id = append_commit(journal.outcomes_path, record)
        # projection: update the live block's Done-when line + marker revision
        changed = []
        if os.path.exists(args.register):
            with open(args.register, encoding="utf-8") as fh:
                preamble, segments = parse_register(fh.read())
            for seg in segments:
                if seg["task_id"] == args.task_id:
                    new_lines = []
                    for line in seg["raw"].splitlines(keepends=True):
                        match = DONE_WHEN_RE.search(line.rstrip("\n"))
                        if match:
                            prefix = line.rstrip("\n")[:match.start()] + \
                                line.rstrip("\n")[match.start():].split(":", 1)[0] + ": "
                            line = prefix + args.done_when + "\n"
                        if MARKER_RE.search(line):
                            line = MARKER_RE.sub(
                                f"<!-- focus-close: task_id={args.task_id} "
                                f"contract_revision={new_revision} "
                                f"commit={commit_id} -->", line)
                        new_lines.append(line)
                    seg["raw"] = "".join(new_lines)
                    changed.append("register block Done-when + marker updated")
            atomic_write(args.register, render_register(preamble, segments))
    print(json.dumps({"task_id": args.task_id, "commit_id": commit_id,
                      "contract_revision": new_revision, "projections": changed},
                     indent=2))
    return 0


# ------------------------------------------------------- update (staging)

UPDATE_FIELD_RES = {
    "step": re.compile(r"^(\s*(?:-\s*)?Step:\s*)(.*)$"),
    "state": re.compile(r"^(\s*(?:-\s*)?State:\s*)(.*)$"),
    "next": re.compile(r"^(\s*(?:-\s*)?Next:\s*)(.*)$"),
}


def cmd_update(args):
    """Locked single-block Step/State/Next edit.

    The helper otherwise wraps only create/close; mid-task field edits
    used to be raw unlocked edits, the route by which foreign state
    once landed in a live block's Step field. `update` edits
    ONLY the named block's Step/State/Next lines, under RegisterLock,
    after the same owner/revision checks close and scope-change apply.

    Journal discipline: the edit is committed FIRST as a correction_event
    in events.jsonl (the closest existing EVENT_TYPES member: a field
    update corrects the block's live-state record; the repair that
    motivated this command was itself journaled as a correction_event
    with class=cross_contamination). The class label defaults to "step_update"
    and is overridable via --class (e.g. a contamination repair). The
    register rewrite is the commit's projection, following the
    scope-change pattern (commit, then project). No new event type was
    added to the enum.

    Byte-safety: the new segment is verified in memory before any write:
    line count unchanged, every differing line must be one of the target
    field lines with its original prefix intact, and the block's
    Done-when / Owner / marker lines must be byte-identical. All other
    segments pass through parse/render untouched, so their bytes cannot
    change. Values must be single-line (a newline could forge lines).
    The block's Updated line is deliberately NOT touched: only
    Step/State/Next are in scope; the journal event carries the edit's
    timestamp."""
    updates = {}
    for field in ("step", "state", "next"):
        value = getattr(args, field)
        if value is not None:
            if "\n" in value or "\r" in value:
                raise Refusal(f"update: --{field} value must be single-line "
                              f"(a newline could forge register lines)")
            updates[field] = value
    if not updates:
        raise Refusal("update: nothing to change: pass at least one of "
                      "--step, --state, --next")
    journal = Journal(args.outcomes_dir)
    with RegisterLock(args.outcomes_dir, args.owner):
        journal.reload()
        require_owner_match(journal, args.task_id, args.owner)
        check_revision(journal, args.register, args.task_id,
                       args.expect_revision)
        if not os.path.exists(args.register):
            raise Refusal(f"{args.task_id}: register {args.register} missing")
        with open(args.register, encoding="utf-8") as fh:
            register_text = fh.read()
        preamble, segments = parse_register(register_text)
        target = None
        for seg in segments:
            if seg["task_id"] == args.task_id:
                if target is not None:
                    raise Refusal(f"{args.task_id}: duplicate live blocks in "
                                  f"register: update refused")
                target = seg
        if target is None:
            raise Refusal(f"{args.task_id}: no live block in register "
                          f"(opened but not projected, or hand-removed): "
                          f"update refused")
        lines = target["raw"].splitlines(keepends=True)
        previous, changed_fields = {}, []
        for field, value in updates.items():
            regex = UPDATE_FIELD_RES[field]
            hits = [i for i, line in enumerate(lines)
                    if regex.match(line.rstrip("\n"))]
            if len(hits) != 1:
                raise Refusal(f"{args.task_id}: {field} line found "
                              f"{len(hits)}x in block (need exactly 1): "
                              f"update refused")
            idx = hits[0]
            match = regex.match(lines[idx].rstrip("\n"))
            previous[field] = match.group(2)
            lines[idx] = match.group(1) + value + "\n"
            changed_fields.append(field)
        new_raw = "".join(lines)
        # byte-safety verification, in memory, before any write
        old_lines = target["raw"].splitlines()
        new_lines = new_raw.splitlines()
        if len(old_lines) != len(new_lines):
            raise Refusal(f"{args.task_id}: update would change the block's "
                          f"line count: refused")
        for old_line, new_line in zip(old_lines, new_lines):
            if old_line == new_line:
                continue
            ok = any(
                UPDATE_FIELD_RES[f].match(old_line)
                and UPDATE_FIELD_RES[f].match(new_line)
                and (UPDATE_FIELD_RES[f].match(old_line).group(1)
                     == UPDATE_FIELD_RES[f].match(new_line).group(1))
                for f in changed_fields)
            if not ok:
                raise Refusal(f"{args.task_id}: update would alter a "
                              f"non-target line: refused")
        for label, regex in (("Done-when", DONE_WHEN_RE),
                             ("Owner", OWNER_RE),
                             ("marker", MARKER_RE)):
            if regex.search(target["raw"]) is not None \
                    and (regex.search(new_raw) is None
                         or regex.search(new_raw).group(0)
                         != regex.search(target["raw"]).group(0)):
                raise Refusal(f"{args.task_id}: update would change the "
                              f"block's {label} line: refused")
        target["raw"] = new_raw
        new_text = render_register(preamble, segments)
        record = {
            "event": "correction_event", "ts": now_iso(),
            "task_id": args.task_id, "class": args.event_class,
            "via": "update", "updated_by": args.owner,
            "fields_changed": changed_fields,
            "previous_values": previous, "new_values": updates,
            "register_sha256_before": sha256_text(register_text),
            "register_sha256_after": sha256_text(new_text),
        }
        if args.note:
            record["note"] = args.note
        errors = validate_records([record], "events")
        if errors:
            raise Refusal("update event failed validation: "
                          + "; ".join(errors))
        commit_id = append_commit(journal.events_path, record)
        atomic_write(args.register, new_text)
    print(json.dumps({"task_id": args.task_id, "commit_id": commit_id,
                      "fields_changed": changed_fields,
                      "projections": ["register block fields updated"]},
                     indent=2))
    return 0


def cmd_project(args):
    journal = Journal(args.outcomes_dir)
    results = []
    with RegisterLock(args.outcomes_dir, args.owner or "projector"):
        journal.reload()
        for rec in journal.records:
            if rec.get("event") == "task_closed":
                changed = project_close(rec, args.register, args.notes_dir)
                if changed:
                    results.append({"task_id": rec["task_id"],
                                    "commit_id": rec["commit_id"],
                                    "applied": changed})
    print(json.dumps({"reprojected": results}, indent=2))
    return 0


def cmd_reconcile(args):
    journal = Journal(args.outcomes_dir)
    _, event_records = read_jsonl(journal.events_path)
    live_ids, unidentified = set(), []
    if os.path.exists(args.register):
        with open(args.register, encoding="utf-8") as fh:
            _, segments = parse_register(fh.read())
        for seg in segments:
            if seg["task_id"]:
                live_ids.add(seg["task_id"])
            else:
                unidentified.append(seg["heading"])
    opened_ids = set(journal.opened)
    terminal_ids = set(journal.terminal)
    unmatched = sorted({
        rec["task_id"] for rec in event_records
        if rec.get("task_id") and rec.get("event") != "canary_result"
        and rec["task_id"] not in opened_ids
    })
    verified_no_evidence = sorted(
        tid for tid, rec in journal.terminal.items()
        if rec.get("verified") and not rec.get("evidence"))
    aging = []
    cutoff = datetime.now(LOCAL_TZ).timestamp() - args.aging_days * 86400
    for tid, rec in journal.opened.items():
        if tid in terminal_ids:
            continue
        try:
            opened_ts = datetime.fromisoformat(rec["opened"]).timestamp()
        except Exception:
            continue
        if opened_ts < cutoff:
            aging.append({"task_id": tid,
                          "age_days": round((datetime.now(LOCAL_TZ).timestamp()
                                             - opened_ts) / 86400, 1)})
    ingress = {"coverage": "unknown", "sample_size": 0, "unknown_ids": []}
    if args.ingress_sample:
        with open(args.ingress_sample, encoding="utf-8") as fh:
            sample = [ln.strip() for ln in fh if ln.strip()]
        unknown = [s for s in sample if s not in opened_ids and s not in live_ids]
        ingress = {"coverage": (f"{len(sample) - len(unknown)}/{len(sample)}"
                                if sample else "unknown"),
                   "sample_size": len(sample), "unknown_ids": unknown}
    report = {
        "opened": sorted(opened_ids), "live": sorted(live_ids),
        "terminal": sorted(terminal_ids),
        "missing_from_register": sorted(opened_ids - terminal_ids - live_ids),
        "live_not_opened": sorted(live_ids - opened_ids),
        "closed_not_opened": sorted(terminal_ids - opened_ids),
        "unidentified_live_blocks": unidentified,
        "unmatched_events": unmatched,
        "verified_without_evidence": verified_no_evidence,
        "aging_opens": aging, "ingress": ingress,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    discrepancies = (report["missing_from_register"] or report["live_not_opened"]
                     or report["closed_not_opened"] or report["unmatched_events"]
                     or report["unidentified_live_blocks"])
    return 1 if discrepancies else 0


OUTCOMES_REQUIRED = {
    "task_opened": ["task_id", "commit_id", "contract_revision", "opened",
                    "title", "owner", "family", "size_class", "risk_tier",
                    "checker_tier", "done_when_ref", "done_when_hash"],
    "task_closed": ["task_id", "commit_id", "contract_revision", "opened",
                    "closed", "title", "family", "size_class", "done_when_ref",
                    "done_when_hash", "risk_tier", "checker_tier",
                    "closed_status", "verification_independence", "verified",
                    "done_when_hash_verified", "verification_route",
                    "layers_fired", "skills_invoked", "cost", "evidence"],
    "contract_revised": ["task_id", "commit_id", "contract_revision",
                         "previous_revision", "authorizing_request",
                         "done_when_hash"],
    "lock_recovered": ["commit_id", "ts", "stale_lock_owner", "recovered_by"],
}
EVENTS_REQUIRED = {
    "correction_event": ["task_id", "ts", "class"],
    "false_completion_event": ["task_id", "ts", "found_by"],
    "escape_event": ["task_id", "ts", "found_by"],
    "canary_result": ["task_id", "ts", "seat", "caught"],
}


def validate_records(records, kind):
    errors = []
    tables = {"outcomes": OUTCOMES_REQUIRED, "events": EVENTS_REQUIRED}
    if kind == "any":
        table = dict(OUTCOMES_REQUIRED)
        table.update(EVENTS_REQUIRED)
    else:
        table = tables[kind]
    for idx, rec in enumerate(records, start=1):
        event = rec.get("event")
        if event not in table:
            errors.append(f"record {idx}: unknown event {event!r} for kind={kind}")
            continue
        for field in table[event]:
            if field not in rec:
                errors.append(f"record {idx} ({event}): missing field {field!r}")
        if event == "task_opened":
            if rec.get("family") not in FAMILIES:
                errors.append(f"record {idx}: bad family {rec.get('family')!r}")
            if rec.get("risk_tier") not in RISK_TIERS:
                errors.append(f"record {idx}: bad risk_tier {rec.get('risk_tier')!r}")
        if event == "task_closed":
            if rec.get("closed_status") not in CLOSED_STATUSES:
                errors.append(f"record {idx}: bad closed_status "
                              f"{rec.get('closed_status')!r}")
            if rec.get("verification_independence") not in VERIF_INDEP:
                errors.append(f"record {idx}: bad verification_independence")
    return errors


def cmd_validate(args):
    header, records = read_jsonl(args.file)
    errors = validate_records(records, args.kind)
    if errors:
        for err in errors:
            print(f"INVALID: {err}")
        return 1
    print(f"VALID: {args.file}: {len(records)} record(s), kind={args.kind}, "
          f"header={'yes' if header else 'no'}")
    return 0


def cmd_event(args):
    if args.type not in EVENT_TYPES:
        raise Refusal(f"event type {args.type!r} not in {EVENT_TYPES}")
    journal = Journal(args.outcomes_dir)
    record = {"event": args.type, "ts": now_iso(), "task_id": args.task_id}
    for pair in args.field or []:
        key, _, value = pair.partition("=")
        try:
            record[key] = json.loads(value)
        except Exception:
            record[key] = value
    errors = validate_records([record], "events")
    if errors:
        raise Refusal("event failed validation: " + "; ".join(errors))
    with RegisterLock(args.outcomes_dir, args.owner or "event-writer"):
        commit_id = append_commit(journal.events_path, record)
    print(json.dumps({"task_id": args.task_id, "commit_id": commit_id}, indent=2))
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    parser = argparse.ArgumentParser(prog="focus_close.py")
    parser.add_argument("--register", default=os.path.expanduser("~/memory/focus.md"))
    parser.add_argument("--outcomes-dir",
                        default=os.path.expanduser("~/workspace/focus-outcomes"))
    parser.add_argument("--notes-dir", default=os.path.expanduser("~/memory"))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("install")
    p.set_defaults(fn=cmd_install)

    p = sub.add_parser("open")
    p.add_argument("--owner", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--done-when", required=True)
    p.add_argument("--id", default=None)
    p.add_argument("--family", default="other")
    p.add_argument("--size-class", default="multi-step")
    p.add_argument("--risk-tier", default="R0")
    p.add_argument("--checker-tier", default="none")
    p.add_argument("--mechanism", default=None)
    p.add_argument("--opportunity-id", default=None)
    p.add_argument("--delegated-run-id", default=None)
    p.add_argument("--source-ref", default=None)
    p.set_defaults(fn=cmd_open)

    for name, status in (("close", None), ("retire", None)):
        p = sub.add_parser(name)
        p.add_argument("--owner", required=True)
        p.add_argument("--task-id", required=True)
        p.add_argument("--expect-revision", type=int, default=None)
        p.add_argument("--done-when-hash", default=None)
        p.add_argument("--verified", action="store_true")
        p.add_argument("--verification-independence", default="self")
        p.add_argument("--verification-route", default="none")
        p.add_argument("--layers-fired", action="append", default=None)
        p.add_argument("--skills-invoked", action="append", default=None)
        p.add_argument("--evidence", action="append", default=None)
        p.add_argument("--agent-minutes", type=int, default=0)
        p.add_argument("--checker-minutes", type=int, default=0)
        p.add_argument("--principal-minutes", type=int, default=0)
        p.add_argument("--authority", default=None)
        p.add_argument("--reason", default=None)
        p.add_argument("--commit-only", action="store_true")
        if name == "close":
            p.add_argument("--status", choices=["completed", "failed"],
                           default="completed")
            p.set_defaults(fn=cmd_close)
        else:
            p.add_argument("--status", choices=["abandoned", "superseded"],
                           default="abandoned")
            p.set_defaults(fn=cmd_close)

    p = sub.add_parser("scope-change")
    p.add_argument("--owner", required=True)
    p.add_argument("--task-id", required=True)
    p.add_argument("--done-when", required=True)
    p.add_argument("--authorizing-request", required=True)
    p.add_argument("--expect-revision", type=int, default=None)
    p.set_defaults(fn=cmd_scope_change)

    p = sub.add_parser("update")
    p.add_argument("--owner", required=True)
    p.add_argument("--task-id", required=True)
    p.add_argument("--step", default=None)
    p.add_argument("--state", default=None)
    p.add_argument("--next", default=None)
    p.add_argument("--class", dest="event_class", default="step_update",
                   help="class label on the correction_event journal record")
    p.add_argument("--note", default=None)
    p.add_argument("--expect-revision", type=int, default=None)
    p.set_defaults(fn=cmd_update)

    p = sub.add_parser("project")
    p.add_argument("--owner", default=None)
    p.set_defaults(fn=cmd_project)

    p = sub.add_parser("reconcile")
    p.add_argument("--aging-days", type=int, default=14)
    p.add_argument("--ingress-sample", default=None)
    p.set_defaults(fn=cmd_reconcile)

    p = sub.add_parser("validate")
    p.add_argument("--file", required=True)
    p.add_argument("--kind", choices=["outcomes", "events", "any"], default="any")
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("event")
    p.add_argument("--type", required=True)
    p.add_argument("--task-id", required=True)
    p.add_argument("--owner", default=None)
    p.add_argument("--field", action="append", default=None,
                   help="key=value (value parsed as JSON when possible)")
    p.set_defaults(fn=cmd_event)

    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except Refusal as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
