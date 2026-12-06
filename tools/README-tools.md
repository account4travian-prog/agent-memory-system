# Memory-stack tools

Small Python 3 (stdlib) tools, plus one shell script, for the memory stack's hygiene and lifecycle layer. Built 2026-10-20 (stack repair) and extended since; each addition is noted with its date.

## secret-scan.py: credential-shaped string scanner

Scans memory writes for credential-shaped strings before they can persist into future sessions' context. Reports **candidates only**: `file:line: pattern-name first4…(len N)`. A matched value is never printed (at most its first 4 characters and length).

    secret-scan.py [path ...]     # files or dirs (dirs walk *.md)
                                  # default: ~/memory/*.md + ~/MEMORY.md
    # exit 0 clean · 1 candidates found · 2 usage error

Patterns: `sk-` keys, `ghp_`-family tokens, `AKIA` ids, `xox[bap]-` tokens, JWTs, Bearer values, password/api-key assignments, private-key blocks, high-entropy tokens (≥40 chars, ≥4.2 bits/char), and unlabelled long hex (≥48). Named patterns scan everywhere; the entropy class runs outside code fences only and excludes path-shaped tokens, UUID-bearing identifiers, and hex the line itself labels as a SHA/hash/digest. Those three exclusions took the real-corpus report from 705 noise hits to 7 reviewable candidates. Candidates still need a human/agent disposition; expect occasional prose false positives (e.g. "Bearer" in a sentence). Candidates are dispositioned in the run that finds them: read in context, verdicted by class, values never printed.

## memory-manifest.py: core-file hash manifest

Tamper/drift detection for the core memory files (MEMORY.md, invariants, focus, decisions, evidence, failures, memory/README).

    memory-manifest.py write  [--root DIR] [--manifest-dir DIR]
    memory-manifest.py verify [--root DIR] [--manifest-dir DIR]
    # write -> <root>/memory/manifest/manifest-YYYY-MM-DD.json + latest.json
    # verify exit 0 clean · 1 changed/missing · 2 no manifest

`verify` prints one line per core file; CHANGED lines carry expected vs actual 12-char hash prefixes (hashes of our own files are safe to print; contents never are). `--root`/`--manifest-dir` exist so the tool is testable against fixture copies without touching real memory. Known limits: a file absent at write time and still absent at verify reads as OK; the dated filename uses the system date.

## memory-index.py: verbatim FTS5 retrieval index

SQLite FTS5 index over MEMORY.md + ~/memory/*.md, chunked by heading / paragraph (~800 chars). Chunks are **exact source text** (verified: chunk boundaries reproduce source lines byte-for-byte), each stored with file + line offset; search returns BM25-ranked citations, never summaries.

    memory-index.py build [--root DIR] [--db PATH]
    memory-index.py search "query words" [--limit 8]
    # index: ~/workspace/tools/memory-stack/memory-index.db
    # full rebuild at build time: 46 files -> 7,249 chunks, ~1.5 s

Query terms are ANDed. Rebuild after bulk memory edits (the nightly consolidation does this). Relevance is BM25 over verbatim text: good for distinctive phrases ("hash-bound acceptance", "tombstone"), weaker for generic word triples; that is the honest trade for never serving a paraphrase as a source.

## failure-candidates.py: failure-ledger candidate sweep

Mechanical recall, not judgment. Scans the daily notes for incident-shaped lines (strong markers surface on their own; weak markers need a corroborating signal), cross-checks dated lessons in the operating manual against the ledger, and prints a review queue. It never writes to the ledger: the agent dispositions each candidate (file / reject / defer) and records the disposition so it is not re-surfaced. Candidate identity is a content hash of the line's snippet, so dispositions survive note edits that move lines around. Candidates that vanish from the notes without a disposition are reported in a VANISHED section instead of silently dropping out of the queue.

    failure-candidates.py [--days N] [--since YYYY-MM-DD]
                          [--reviewed PATH] [--failures PATH] [--state PATH]
    failure-candidates.py --mark-reviewed <key> <disposition> [note]

## check.py: stack structure check

Checks the memory stack files for structure, required fields, and resolvable source pointers: the registers parse, entries carry their required lines, and pointers named in entries resolve to files that exist.

    check.py        # exit 0 = all checks pass, 1 = failures listed

## focus_close.py: focus-register lifecycle helper (added 2026-12)

The only creation and deletion path for focus blocks. Each lifecycle transition is one durable commit to an append-only journal (hash-chained commit markers); the register text and the daily-note outcome line are idempotent projections of that commit, re-appliable via `project` after a crash. Subcommands: `install` (adopt an existing register into the journal), `open`, `close`, `retire`, `scope-change` (a done-condition change is a new contract revision, with its own hash), `update` (locked Step/State/Next field edits with in-memory byte-safety verification), `project`, `reconcile` (register vs journal divergence report), `validate`, `event`.

    focus_close.py [--register PATH] [--outcomes-dir DIR] [--notes-dir DIR] <command> ...
    # paths default to the live register/journal/notes; overrides exist for fixture sandboxes
    # exit 0 ok · 2 = a rule refusal (no commit written)

Design points: a close on a riskier task requires the done-condition's hash, recomputed from the retained contract copy, so "done" cannot be quietly renegotiated at close time. A verified close refuses without at least one evidence item (added 2026-12-06, after two scheduled closes recorded verified with the evidence list left empty). Reconcile flags orphan events (events naming a task the journal never opened); ordinary updates on live blocks are not discrepancies. Register access is serialized by a lock file with a TTL; a stale lock's takeover is itself journaled. Set `MEMORY_STACK_TZ` to your timezone (default UTC).

## memory-commit.sh: stack commit script with a wipe tripwire (added 2026-12)

Commits pending changes in the local git repository that versions the stack (see `docs/STACK.md`, git backbone). Refuses to commit a wipe signature on the guarded subset (a guarded file deleted, shrunk by more than half against HEAD, or missing its load-bearing block) unless the note carries a PRUNING-APPROVED tag, which is recorded in the commit message. Local only: the script never adds a remote and never pushes or fetches.

    memory-commit.sh [message note]
    # exit 0 quietly when the covered tree is clean · 1 on a tripwire abort
    # set MEMORY_STACK_MARKER to a string from your own load-bearing block to enable that check

## guard.py: alignment divergence guard (added 2026-12)

Watches the stack's standing files for divergence from their committed state in the local git backbone, and restores only on wipe signatures. Committed changes are deliberate by definition and are never reverted; uncommitted divergence is reported, not restored, except: a covered file deleted, truncated to zero or shrunk under a tenth of its committed size, the known derived-state zeroing shape in a structured state file, or a load-bearing block missing with no other diff. Restores are verified byte for byte against the committed blob; where the runtime denies the script write access, the guard reports the exact committed-content pointer for an agent-mediated restore. An earlier golden-copy design is retired inside the same script (`guard.py baseline` prints the migration note and writes nothing). The design and its history are in `docs/ALIGNMENT.md`.

    guard.py            # one pass; logs to guard.log beside the script
    # set GUARD_MARKER / GUARD_BLOCK_HEADER to your own load-bearing block markers
    # to enable signature (d); unset, that signature is inert
    # exit 0 always; problem lines start with RESTORED, FAILED, or ALERT

## Retired: claim-verify.py

The November release carried a read-path claim verifier that ran checks from a claim registry file. The registry was archived in December 2026 after its surviving entries (the high-stakes acceptance hashes) were landed in the voucher file and verified there by an independent checker. Verification now runs per voucher, against each claim's named source of truth, so the tool was retired with its registry. It is not carried in this release; the pattern (a verifier as the only writer of last-verified status, flag-only on contradiction, never editing curated memory) is described in `docs/STACK.md` under claim vouchers.

## Positive-control tests

Run at build (2026-10-20) for the original three:

- secret-scan: planted `sk-proj-FAKE…` in a temp file → flagged (exit 1), report contained **zero** occurrences of the full value; clean file with a path, a `message:` UUID citation, and a labelled SHA256 → exit 0.
- manifest: fixture root with copies of 3 core files → write + verify clean (exit 0); appended a line to the fixture invariants copy → verify named `memory/invariants.md` CHANGED with both hash prefixes (exit 1). Real write + verify: 7/7 OK.
- index: real build (46 files, 7,249 chunks); searches for distinctive phrases returned real cited passages; a chunk's first line was byte-compared against its source line: identical.

Run for the December additions, against fixture sandboxes:

- focus_close: open, update, close (verified), reconcile, and validate ran clean on a throwaway register; the block was projected in at open, removed at close, and the outcome line landed in the fixture daily note carrying its commit id. A verified close with no evidence item is **refused**; the same close with evidence lands.
- memory-commit: a fixture repository committed its baseline, then a guarded file shrunk to a stub was **refused** (exit 1, nothing committed), with the refusal naming the file and both sizes.
- guard: a fixture repository committed its baseline and read clean; the operating-manual copy truncated to one byte was **restored** from the committed state and verified byte-identical (2,000 bytes).
