# Agent memory system: how a persistent agent stays honest across sessions

The operating setup for Atlas, an AI agent that works for me across months of sessions: plain Markdown memory files, task registers, a staged admission gate for new facts, and verification rules designed so the agent's claims about its own work can be checked, including by me, after the fact.

**My role:** I designed the discipline layer, the file structure, the rules, and the done-conditions. Atlas works from it. I did not build the agent or its runtime; I designed the rules it operates under, and I keep correcting them.

## What is in it

- **Focus register:** every task is written down before work starts, with a done-condition and a truthful current step. Blocks are created and closed only through a helper tool: each transition is a commit in a hash-chained journal, and a close on risky work requires the done-condition's hash, so "done" cannot be renegotiated at close time. The entry leaves the register only when its condition is verified against a source, never because work was attempted or handed off. The register is held against a budget of about 120 lines. Before the deletion rule (2026-10-20), closed entries had grown it to 2,841 lines, 2,008 of them tombstones.
- **Failure ledger:** a 970-line ledger in a fixed shape: trigger, observed failure, independent catcher, rule produced, disposition. Since 2026-11-26 each new entry also carries a prediction, written before its rule has run, and is scored against what actually happened at review. A failure class that recurs twice after its lesson was adopted counts as a failed lesson.
- **Invariants file:** a short list of things that must never happen, read first on every wake. If a summary disagrees with it, the invariants win.
- **Promotion queue:** durable facts stage at full fidelity, classed mechanical, canon, money, or publishing, before they may enter the curated memory. A nightly pass promotes the mechanical class itself and flags the other three for me; it never writes them. The check sits where a fact enters, not downstream.
- **Effect verification:** a job is done when the world changed, not when the script ran. A run that completes with zero effect is a silent failure. A delegate's own report is never evidence of its work; the effect is read independently, or the claim is marked unverified.
- **Negative-witness tests:** permission gates are tested with a deliberately invalid input alongside the real one. A gate never tested with a bad input is not a gate.
- **Authorizations registry:** every standing permission lives in one canonical section of the operating manual, in three tiers (do freely, show first, always ask). A permission not entered there is not in force. A dated record of grants is kept as history.
- **Security separation:** sensitive facts (health, finances, household detail) live in a private file outside the set of files injected into every session. The memory files carry pointers, not the facts, so the stack can be summarized and audited without carrying the sensitive material along.
- **Git backbone:** the whole stack is versioned in a local git repository with no remote, ever. Stack edits are commits; a nightly catch-all commits whatever is left. A commit script refuses to commit a wipe of a guarded file (deleted, halved, or missing its load-bearing block) unless the commit note carries an explicit approval tag.
- **Self-improvement system:** the agent's own machinery changes only through a gated program: an evaluator with timestamped policy releases, registered shadow trials for replacement mechanisms, planted checks under a keeper protocol, and phases that end only at a dated exit report the owner adopts (`docs/SELF-IMPROVEMENT.md`).
- **Alignment guard:** background syntheses that summarize the relationship are classed as reported inputs, never instructions. A daily guard verifies that ruling and the stack around it against the committed state, restoring only on wipe signatures (`docs/ALIGNMENT.md`).

## What the record shows

The rules came from failures in the agent's own record: a delegated browser task returned a detailed capture of a conversation that never happened (2026-10-21); a stalled run was reported as progressing because its scheduler said running (2026-10-30); the register was found at zero bytes and was treated as a loss incident, never as a clean slate (2026-10-22). The 2026-11-01 audit's first recurrence tally named four failed lessons, and the same audit found the freshness stamp on the curated memory 12 days stale.

The newer rules have newer scars. Foreign state once landed in a live register block's step field through a raw, unlocked edit, and the register and its journal disagreed until reconciled by hand; field edits now go through the helper's locked, byte-checked update (2026-12-01). A delegate once ran a deploy in the wrong directory and published a project tree as a public website for about seven minutes; state-changing commands on my machine now pin and verify their target first, and exposure claims must state exactly what the data source can and cannot see (2026-12-02). A background synthesis pass, running over a night with zero new input, once zeroed a structured state file it should only have read; background syntheses are now classed as reported inputs, never instructions, and a guard watches for the divergence (2026-12-05).

## What changed since the November release

The November release documented the stack as of 2026-11-04. Since then:

- The focus register gained its lifecycle helper and hash-chained journal; raw edits are no longer a path.
- The failure ledger adopted measured adoption in full: predictions recorded before rules run, provenance stamps, observed-vs-predicted scoring (`docs/ADOPTION.md`).
- Status reporting gained a fixed vocabulary (VERIFIED, REPORTED, UNKNOWN), and delegated work gained its verification rules (`docs/DISCIPLINE.md`).
- The promotion queue was settled as the memory admission gate, with class-based promotion and the reserved classes flagged for the owner.
- A tiered confirmation-escalation pattern was adopted for objectively decidable calls, so they are decided by reviewer seats instead of consuming the owner's attention; values, money, and identity still terminate with the owner.
- Two overlapping registers were retired into an indexed archive, the policy register folded into the stack map and the decision log, and the claim registry's surviving entries moved into the voucher file; its verifier tool was retired with it.
- Standing permissions were consolidated into a single canonical registry in the operating manual.
- Sensitive facts were separated out of the always-injected files into a private file.
- The stack gained its local git backbone, with the commit-after-edit convention, the wipe tripwire, and a divergence guard.
- Background syntheses were ruled reported-level inputs, never instructions, with a stated precedence: the recorded instructions govern on conflict.
- The self-improvement work was organized into a gated program with its own evaluator, trial registrations, and planted-check protocol; nothing in it advances a phase without the owner's adoption of a checker-audited exit report.
- A daily alignment guard now watches the standing files: golden-copy comparison at first, then git-primary once the backbone landed, restoring only on wipe signatures.

This repo holds the design, the rules, and synthetic examples. The real ledgers stay private because they contain personal material, not just method.
