# Measured adoption

How lessons get adopted in this system, and how the system knows whether an adoption worked. The failure ledger is where lessons live; this document is the format they are adopted under.

## The base format

Every lesson or rule adoption records four things:

- **A metric:** the observable that should move (usually a recurrence count for a named failure class).
- **A baseline:** the metric's value when the lesson is adopted.
- **A review date:** when the adoption is scored.
- **A disposition on miss:** what happens if the metric does not move (keep, revise, or revert), decided at adoption time, not at review time.

A failure class that recurs twice after its lesson was adopted is a **failed lesson**, and it is surfaced as one. The nightly consolidation tallies recurrences mechanically, so the verdict does not depend on anyone remembering to check.

## The SIM extension

Adopted 2026-11-26, prospective only from that date, after a published method paper on prediction-before-evaluation in agent self-improvement (arXiv:2611.18856). Four requirements on top of the base format:

1. **Prediction before evaluation.** At adoption, record the specific cases or failure classes the change is expected to affect, and the expected direction and rough size of the effect. At review, record **observed vs predicted** in the same entry. A prediction miss is a miss, with the same weight as a metric miss. A prediction written after the outcome is known is testimony, not a prediction, and is never retrofitted onto an older entry.
2. **Provenance.** The entry names the context the baseline was measured in: the domain and task, and the model, harness, and tool versions where relevant. A baseline without a context is a number without a unit.
3. **Attempt history, not root cause alone.** An adoption entry points to the attempts it rests on: a failure-ledger entry, outcome lines, a register block's tried list. A root-cause statement with no attempt history behind it is not an adoption.
4. **Transfer check.** When the model, the benchmark, the domain, or the tool changes, inherited adoptions are re-assessed against the new context before being relied on. Transfer is not assumed.

Entries group under the recurring problem they address (their class, and what they are a recurrence of), not by date alone. Two adoptions for the same class are one story, and the ledger keeps them together.

## How it lands in the failure ledger

New ledger entries carry the extension inline:

- The **class line** carries the class, the catcher, a cost grade, what the entry is a recurrence of, and a provenance stamp (the model, harness, and tool context the failure occurred in).
- The **rule produced** is written with a **predicted effect** line: the specific recurrence or case the rule is expected to prevent or change, written before the rule has run.
- At review, an **observed** line is appended under the prediction. The prediction itself is never edited after the fact.

Entries from before the extension keep their original shape. Nothing is backfilled: the ledger's history is evidence, and rewriting it to fit a new format would destroy the thing the format exists to protect.

## Worked shape (synthetic)

```markdown
## 2026-11-30: status report claimed a delivery that never landed
class: attempted-as-confirmed · catcher: the principal · cost: M · recurrence_of: 2026-10-30
provenance: agent harness vX, scheduler-driven run

- **Trigger:** A scheduled job reported its output as delivered.
- **Observed failure:** The report cited the job's own run log as proof. The message was never in the thread.
- **Independent catcher:** The principal, who looked at the thread and found nothing.
- **Rule produced:** A delivery claim requires an independent read of the destination, never the sender's log.
  - **Predicted effect:** zero attempted-as-confirmed claims in status reports over the next 30 days.
  - **Observed (2026-12-30):** zero recurrences; one near miss caught by the read-back step itself. Prediction holds.
- **Disposition:** Closed. Rule stands; class stays on the nightly recurrence tally.
```

The example is invented. The shape is the real one.
