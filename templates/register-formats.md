# Register formats

The shapes the memory registers are written in. Every example here is synthetic: the formats are real, the content is invented.

## Focus block

Blocks are created and closed by the register helper (`tools/focus_close.py`); the marker line binds the block to its journal commit.

```markdown
## F-Water-the-example-plants-d21614 · Water the example plants
<!-- focus-close: task_id=F-Water-the-example-plants-d21614 contract_revision=1 commit=cm-0000000000000000 -->
- Owner: agent
- Opened: 2026-01-01 09:00 UTC
- Done when: plants watered and the empty can is back on the shelf
- Step: registered via focus-close helper
- State: planned
- Next: fill the can
- Updated: 2026-01-01 09:00 UTC
```

Field rules:

- **Done when** is a verifiable condition, not an activity. "Work on the report" is not a done-condition; "the report file exists at the destination and a reader confirms it opens" is.
- **Step** is the current truth of the work, kept current while the task runs, not a plan written at open and left stale.
- A block leaves the register only when its done-condition is verified, and the close is journaled the same run (tombstone rule, `docs/STACK.md`).

## Decision entry

Append-only. Amendments are new dated entries; the old entry is marked superseded with a pointer, never rewritten.

```markdown
## 2026-01-02: Ship the summary by email, not by link
- **What:** Outbound summaries go as email attachments; shared links are not used.
- **When:** 2026-01-02.
- **Why:** Two link recipients could not open the file (permission wall). Alternative considered: widening link permissions, rejected because it exposes the whole folder. Reversal condition: the hosting tool gains per-file sharing.
- **How:** Owner directive.
- **Status:** active.
- **Machinery:** the send checklist in the operating manual now names attachments as the default route.
```

The **How** sets the entry's weight and who may reverse it. The **Machinery** line is required for entries born from a failure or a dismissal: the entry is not done when it is written, it is done when the fix is in the machinery.

## Failure entry

Trigger, observed failure, independent catcher, rule produced, disposition. Entries under the measured-adoption extension (`docs/ADOPTION.md`) add the provenance stamp, the predicted-effect line, and the observed line at review.

```markdown
## 2026-01-03: status report claimed a delivery that never landed
class: attempted-as-confirmed · catcher: the principal · cost: M · recurrence_of: none
provenance: agent harness vX, scheduler-driven run

- **Trigger:** A scheduled job reported its output as delivered.
- **Observed failure:** The report cited the job's own run log as proof. The message was never in the thread.
- **Independent catcher:** The principal, who looked at the thread and found nothing.
- **Rule produced:** A delivery claim requires an independent read of the destination, never the sender's log.
  - **Predicted effect:** zero attempted-as-confirmed claims in status reports over the next 30 days.
  - **Observed (2026-02-02):** (appended at review; the prediction above is never edited)
- **Disposition:** Open until the review date, then closed, revised, or escalated as a failed lesson.
```

## Evidence row

One row per claim: the claim, its source, when it was last checked, and the gate that owns re-checking it. The citation carries the surface's own version (a commit hash, a schema version, a served version string), not just the read date: a date receipts the reader's diligence, not the field's stability.

```markdown
| Claim | Source | Last checked | Review gate |
|---|---|---|---|
| The export tool writes UTF-8 without a BOM | tool source, commit a1b2c3d4; fixture run in the run log | 2026-01-03 | re-check on any tool upgrade |
```

## Promotion-queue line

One line per staged fact: class, the fact at full fidelity, and a source pointer. Only lines carrying the admission line (class plus source) are eligible for the nightly promotion step, and only the mechanical class is promoted automatically (`docs/STACK.md`, the admission gate).

```markdown
- [class: mechanical] The nightly export job runs at 03:40 local and writes to the exports folder. Source: the job definition, read 2026-01-03.
- [class: money] (flagged for the owner; the nightly pass never writes this class)
```
