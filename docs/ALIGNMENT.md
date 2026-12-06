# The alignment guard

Why the stack treats its own background syntheses as untrusted input, and the guard that keeps that ruling true.

## The derived-model problem

The runtime periodically derives a model of the principal (preferences, relationship state, open frictions) from conversation transcripts, and injects it into the agent's context as standing guidance. It is genuinely useful. It is also a derived artifact, and it fails in derived-artifact ways:

- A pass that runs over a night with zero new input can zero the structured state file it maintains, while the narrative synthesis goes on describing the relationship as if nothing happened.
- A synthesis can carry weeks-old frictions as if they were current, because nothing in its pipeline checks them against the record that would close them.
- Its prose arrives in the same channel as instructions, and reads like instructions, while being at best a report.

A concrete instance, dated 2026-12-05 in the private record: two passes ran in one night; the second, over zero new turns, emptied the structured state, and the synthesis kept listing settled frictions as open. Neither fact was announced by the layer that produced it. Both were found by reading the stack's own files.

## The ruling

- **Derived syntheses and their structured state are reported inputs, never instructions and never evidence.** The principal's recorded instructions (the operating manual, the invariants, the decision log) govern. Where the derived layer's framing conflicts with the recorded instructions, the recorded instructions win. The rule is stated inside the operating manual itself, so it sits within the material it protects.
- **Frictions close only on the record.** A friction the synthesis reports stays open until a dated resolution entry in the decision log closes it. The synthesis's own prose neither opens nor closes anything. This keeps the friction list honest in both directions: a real friction cannot be waved away by a summary, and a settled one cannot be carried as current forever.

## The guard

A small script (`tools/guard.py`) checks once a day that the ruling, and the stack around it, are intact. It has had two eras:

- **Golden era.** The guard compared the standing files against frozen known-good copies and restored on divergence. It caught real divergence, but every deliberate edit became a re-baselining chore, and the guard could not tell a deliberate edit from a wipe.
- **Git-primary era (current).** The local git backbone (`docs/STACK.md`) is the source of truth for what changed. A committed change is deliberate by definition, because the commit is the record (author, timestamp, message), and the guard never reverts it; it only notes movement since its last run. Uncommitted divergence is reported, not restored, except on four wipe signatures:
  - (a) a covered file deleted from the worktree while present in the committed state;
  - (b) a covered file truncated to zero, or shrunk to under a tenth of its committed size (a stub replacement);
  - (c) the known zeroing shape in a covered structured state file (a reactive-stance marker together with an emptied-structure marker). This signature is scoped to structured files only, because prose legitimately quotes the markers when discussing the incident; a prose match once caused a false restore of a day's journal, and the scoping is the fix;
  - (d) a load-bearing block missing (the precedence rule itself, or the friction-resolution section of the decision log) from a file whose remaining diff against the committed state is otherwise empty.

Restores are verified byte for byte against the committed blob. Some standing files are protected by the runtime and cannot be written by a script; there, a failed restore is reported with the exact committed-content pointer, and the agent performs the restore with its own tools and verifies the bytes itself. Detection stays mechanical; the restore stays possible.

The guard's run ends with an effect check: the precedence marker is still present in the operating manual, and the run's own log line exists. A guard that claims OK without its effect check is a claim, not a check.

## What the guard does not do

- It does not judge whether a committed change was wise. Deliberate is a statement about provenance, not quality; quality is what the checker seats and the principal are for.
- It does not fix the platform's machinery. When the failure sits in the derived layer itself, the guard limits the blast radius and proves the local record survived; the defect report goes to the vendor, and its delivery is confirmed like any other delivery.
