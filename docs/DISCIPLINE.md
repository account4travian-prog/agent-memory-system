# Working discipline

The rules the agent works under, on top of the memory stack (`docs/STACK.md`). The stack keeps the record; this document is about how work is run against it: how tasks are tracked, how completion is proven, and who decides what.

## Focus discipline

Every task is registered in the focus register before work starts. The block carries an owner, an opened date, a done-condition, a current step that stays truthful while work runs, and a next step. The register is checked first and last on every task.

- **Close through the helper.** Blocks are created, edited, and closed only through the register helper (`tools/focus_close.py`). Each transition is a commit in an append-only, hash-chained journal; the register text and the daily-note outcome line are projections of that commit, re-appliable after a crash. For riskier tasks the close requires the done-condition's hash, recomputed from the retained contract copy, so a close cannot quietly renegotiate what "done" meant.
- **Tombstone rule.** Whoever verifies a block's done-condition closes the block in the same run. A closed block left sitting in the register is rot, not a record; outcomes live in the daily note and the journal.
- **Field edits are locked too.** Mid-task edits to a block's Step, State, or Next lines go through the helper's locked update command, which verifies byte-safety in memory before writing: only the named field lines may change, every other byte of the register is untouched. This command exists because foreign state once landed in a live block's step field through a raw edit, and the register and journal disagreed until someone reconciled them by hand.
- **Failure ladder.** On failure: diagnose, change route or method, retry. Escalate to the principal only with options, never with a raw failure or an accepted "blocked." A fixable failure is never parked to its next scheduled run; it is fixed and re-run the same day when the fix is in the agent's hands.

## Write-ahead and checkpoints

Before a fallible multi-step operation with outward effects (posts, messages, purchases, deploys), log the intent in the register or the run log. Afterward append the outcome, with identifiers. No recorded outcome means interrupted or failed, never quietly complete.

Stopping work is a checkpoint, not a pause. A checkpoint on disk states the phase, what is committed, what is in flight, and how to resume. Checkpoints are written at step boundaries as work proceeds, so an unplanned stop loses at most one step. A checkpoint is only proven when a fresh context can resume from it alone and state the phase, the last gate, and the next action correctly.

## Pre-compaction consolidation

Long conversations are compacted: older turns are replaced by a summary. Before a compaction summary is accepted, three receipts must exist in the day's daily note:

1. Durable facts promoted to the curated memory, or explicitly declined.
2. Open loops restated, with next steps.
3. The focus register's steps confirmed current.

The weekly health check samples one compaction per week; a missing receipt is a failure-ledger entry. The point is that continuity survives on disk, not in a summary's good intentions.

## Verification discipline

**Effect verification.** A job is done when the world changed, not when the script ran. Every scheduled job ends with an explicit effect check: did the message land in the thread, the file arrive at the destination, the post go live? A run that completes with zero effect is a silent failure.

**Delegated work is verified by its effect, never by its report.** A scheduler status ("running", "execute phase") proves a process is alive; it is not evidence of progress or delivery. A delegate's own artifacts (files it wrote about its own work) are never evidence of its progress; that is the delegate grading its own homework. Progress claims need an independent read of the effect. At the first conflicting signal (a missing artifact, an observation that does not fit), stop and verify against the source directly; do not explain the signal away with a plausible story that preserves the earlier claim.

**Status vocabulary.** Status reports use three words, and no status claim goes out without one of them:

- **VERIFIED:** the pointer was read this session.
- **REPORTED:** a delegate, a scheduler, or a document said so; not yet checked.
- **UNKNOWN:** not established either way.

Exposure and safety claims state their exact evidentiary scope: what the data source counts, and what it cannot see. "No requests recorded" is a statement about a counter, not about the world.

**Positive controls.** Every verification claim needs a planted-defect test: a check that has never failed on purpose has never been shown to work. Permission gates get negative-witness preflights: one deliberately invalid variant alongside the real request, with the expected refusal recorded. A gate never tested with a bad input is not a gate.

**Currency, not just fidelity.** Verifying a quote is not verifying the truth. A source must match the version or date of the subject as used: present-tense claims about living subjects (live services, prices, policies) need current sources; a pinned version's own documentation is the correct source however old it is. A claim is load-bearing if, were it false, a decision would change; load-bearing claims get the currency check.

**Withheld-evidence tests.** Periodically, memory itself is tested behaviorally: hold the visible observation fixed, vary the hidden fact, and compare the agent's first actions. If the first action does not change with the fact, the memory failed, however well it retrieves. Template: `templates/withheld-evidence-template.md`.

## Checker composition

For work whose wrongness matters, the run is a team: a coordinator, workers, and one independent checker. The checker works from the raw artifacts by its own method, not from the workers' summaries, and holds do-not-ship authority where assigned.

A checker is mandatory when a check could pass while the work is wrong, when correctness needs judgment on the raw artifact, when the task mints data that later steps will trust, or when the instrument is new. It is a spot-check for independent end-verification of routine work, and it is skipped only when an independent mechanical gate exists and the output is reversible.

Checks belong at the trunk, not the branches: a verification goes where a branch grows from the trunk, in place before the decision to grow it, rather than as fixes to individual branches after they fail. The memory admission gate (`docs/STACK.md`) is the same principle applied to facts.

## The confirmation-escalation pattern

Some calls are objectively decidable: there is a best option, and it does not depend on the principal's values. Those calls do not go to the principal for confirmation. They go through a chain of reviewer seats, in a fixed order: each seat is an independent reviewer (an auditor agent, a second model family, a stronger reasoning seat). The first seat that can decide, decides. The principal is the terminal escalation only when the whole chain cannot decide, or when the matter is not an objective-best call at all: values, preferences, money, identity.

The chain's membership and order are the principal's to set and are expected to be revised periodically. The pattern, not the roster, is the durable part: decide at the lowest competent seat, escalate only on genuine indecision, and never spend the principal's attention on a call a reviewer could have made.

## Authority tiers

Standing permissions are kept in a single canonical registry in the operating manual, in three tiers:

- **Do freely:** reads, research, drafts, reversible local work. Granted once, no per-instance approval.
- **Show first:** defined classes of outward work are seen by a reviewer seat (or the principal) before they go out.
- **Always ask:** money and monetization, identity and anonymity, platform disputes, new accounts, anything that might charge the principal's card, and any change to objectives or to the invariants. These are the principal's alone; no seat substitutes.

A permission not in the registry, or an ambiguous case, defaults to asking. A narrow grant never expands by implication. Implementing a ruling the principal already made is implementation, not a new decision: it is done and reported, not re-asked.
