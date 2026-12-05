---
status: accepted
date: 2026-12-05
decision-makers: the owner (oversize: first spec review; rejected compile: second; runner failures: conformance review); Claude (hang, Java, heap)
---
# A tile mkgmap rejects or that is over 20 MiB is left out with a warning; a hang, a jar or Java fails the cell

## Context and Problem Statement

A cell that fails keeps its previous entry, which has no `tile`, so the plan would choose it again every
run, forever: about 10 minutes of elevation and one of 48 slots each time. The largest split cell has
17.9 MB of gzip input and could compile to over the 20 MiB file limit.

## Considered Options

- Leave the tile out (`tile.bytes` 0 at the current version) with a `::warning::`
- Fail the cell
- A tile per quarter for an oversize split cell

## Decision Outcome

Chosen: **left out with a warning** when mkgmap exits with an error, writes no tile, or writes one over
20 MiB (owner, 2026-12-05): the cell is published with its layer files and the reader compiles it
itself, as today. Rejected: failing (the endless loop), a tile per quarter (four files and joins for a
case not yet seen).

Claude's, where the cause is not the cell's: **the cell fails**, keeping its previous files, when mkgmap
runs over 10 minutes (it is then ended, so a hung JVM can't hold the job to its 300-minute limit), when a
jar isn't its pin, or when Java can't run (a step checks Java before any cell). The JVM runs with
`-Xmx6g`.

Refined by the owner after the conformance review (2026-12-05): "mkgmap rejects" means mkgmap's own
failure, told apart by its `Mkgmap version` line on stderr. A JVM that exits before that line (it can't
reserve its heap, can't load the jars) or a run ended by a signal (killed for memory) is the runner's
failure and fails the cell, so it is retried. Rejected: leaving every non-zero exit out, which would
silently mark up to 48 cells a run as built without tiles until the tile version is bumped.

### Consequences

- Good, because no cell loops, and a runner problem doesn't silently mark thousands of tiles as built.
- Bad, because a left-out tile is only a warning; a cell with `tile.bytes` 0 and polygons is legitimate,
  so the deploy job doesn't check that pairing.
