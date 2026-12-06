# The self-improvement system

How the agent's own machinery is allowed to change: slowly, on evidence, with independent checks, and never past a boundary the principal has not adopted. The failure ledger (`docs/ADOPTION.md`) is where lessons are recorded. This document is the machinery that decides whether a proposed change deserves to replace what is running.

## The loop

Failures are recorded in the ledger with their catchers and the rules they produced. Lessons are adopted under measured adoption: a metric, a baseline, a prediction written before the rule runs, a review date, a disposition on miss. Machinery changes that a lesson calls for are built in gated waves and scored by audits. A failure class that recurs twice after its lesson was adopted is a failed lesson, and the verdict is mechanical, not a matter of anyone remembering to check. A change with no failure behind it and no metric in front of it is not an improvement; it is churn.

## The evaluator

Scoring machinery lives in its own namespace, separate from the work it scores, so the thing being measured never grades itself.

- **Policy releases are versioned and digest-pinned.** The rules a scorer applies ship as a release with a recorded digest. A release may not score anything until its digest has been externally timestamped (an RFC 3161 anchor), and the anchor receipt is kept with the release. First use of any version requires its anchor to be sent first.
- **The journals are hash-chained.** Outcomes and events are append-only logs whose records chain by hash, so a later edit to history is detectable rather than deniable.
- **Acceptance is hash-bound.** Acceptance of a high-stakes artifact binds the artifact's exact content hash. Any later edit voids the acceptance, and the gate re-presents the full text, never a summary of it.

## Registered trials

A replacement mechanism does not displace an incumbent on argument. It runs a paired shadow trial, registered in writing before the first case:

- The registration states the question, the minimum gain worth switching for, the calibration bar, the seats (who authors the fixtures, who holds the answer keys, who scores, who audits what enters), the stopping rules, the hard caps, and the expiry. On expiry or an inconclusive result, the incumbent stays.
- **Calibration comes first.** The scorer judges fixtures whose keys are held by an independent seat. Its judgments are hash-committed before the keys are revealed, and the key holder recomputes the agreement independently. A scorer that has not passed calibration does not touch a real case.
- **Enrollment captures the original request at ingress**, before any handling. Underspecified cases are excluded by rule and counted, never enrolled and never quietly repaired into well-specified ones.
- **Targets come after observation.** A counting window first measures how many eligible cases actually flow; the case targets computed from that count are signed by the principal before enrollment opens. The registration states its expected outcome honestly (in the first run of this pattern: diagnostic, not decisive).

## Planted checks and the keeper protocol

The memory admission gate (`docs/STACK.md`) has a second trunk: planted checks, or canaries, that test whether the system's own gates fire.

- A keeper seat issues the canaries. Their expected answers are committed as salted hashes held by a second seat, so the system under test cannot read the answers in advance. The principal spot-draws cases on a schedule and compares outcomes against the commitments.
- **A canary channel that cannot be confirmed working means no canaries are planted.** A silent channel would read as coverage it does not provide. The rule came from a real miss: an audit packet that never registered with its reviewer was read, for five days, as reviewer delay. Silence meant nothing was in flight, not that something was still being reviewed.

## Waves and checker seats

Builds run in waves: a coordinator, workers, and one independent checker. The checker re-derives the load-bearing claims by its own route, from the raw artifacts, and holds do-not-ship authority where assigned. A wave closes on the checker's verdict, not on the workers' reports. Defects a checker finds are carried forward as named items with owners, never absorbed silently into the next wave. The composition rules are in `docs/DISCIPLINE.md`.

## The maintenance lattice

Scheduled self-checks keep the stack honest between projects, each ending in an effect check:

- A **nightly consolidation** (register sweep, ledger tallies, staleness flags, secret scan, promotion step, hash chain, catch-all commit).
- A **weekly health check** (structural checks over the whole stack, including the evaluator and the git backbone, plus the monthly failure-class roll-up).
- A **daily roll call** that verifies critical scheduled jobs by their effects, not their run status. This is the designated successor to an earlier watchdog design, retired when its ledger went quiet: the roll call reads per-job effect heartbeats instead of polling.
- A **monthly liveness audit** of whether the ledger's rules are still alive and mechanized, or have decayed into prose.

A scheduled run that completes with zero effect is a silent failure, and is treated as one.

## Phase gating

Improvement work is organized in phases. A phase ends at a dated exit report, audited by a checker seat, stating what was built, what the measurements show, and what remains open, including every carried item by name. The next phase does not begin until the principal adopts the report. Inside a phase, the agent's autonomy is broad and recorded; past the phase boundary, nothing is self-granted. An earned-autonomy dial has been designed to the same standard (counted evidence behind each step, reviewed by a seat other than the one that benefits from it; it would move review intensity inside existing grants, never expand them). The dial is a design only: adoption is reserved to the principal at the exit report, and it is not in operation.
