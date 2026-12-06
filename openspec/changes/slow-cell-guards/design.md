# Design: slow-cell-guards

## Context

- `classes.polygons` turns a class raster into polygons with `rasterio.features.shapes` over the whole
  buffered cell, then simplifies each with `preserve_topology=True`, filters by area, reprojects,
  repairs with `make_valid` when needed, and clips to the cell.
- Measured on `157_-441`'s 2 m tier 0 raster (4 cores, 16 GB, 2026-12-06):
  - whole (today): 758,166 polygons; the largest, 5,528,507 points and 262,940 holes, took 2,072 s to
    simplify without topology; with topology the cell ran past 80 minutes.
  - 2,048 px (4 km) blocks: 770,391 polygons, 21,356,283 points, 800 s, slowest polygon 105 s.
  - 1,024 px (2 km) blocks: 784,851 polygons, 21,398,760 points, 252 s, slowest polygon 7.9 s.
  - each ring simplified alone: 6 s, but invalid; `make_valid` on it ran past 15 minutes.
- Pixel sizes in use: 2 m and 3 m (tier 0), 9, 18, 36 and 72 m (tiers 1–4). Every frame's origin is
  snapped to 72 m (`GRID_SNAP_M`), so neighbouring cells in a UTM zone share each pixel grid.
- The longest healthy cell seen took 22 minutes (`157_-442`, 1,329 s here). The build job's limit is
  300 minutes for 3 cells.
- A cell's failure is known to the deploy job today only as a planned cell with no folder in its job's
  artifact; `failed.json` is written but read by nothing.

## Goals / Non-Goals

**Goals:** no cell can hold a job for hours; a log that shows where a cell stopped; one bad cell never
delays new work; cells that cross a block or cell edge still meet.

**Non-Goals:** rebuilding published cells; changing tiers 1–4; making the whole build faster.

## Decisions

### D1. Blocks of 2,304 m at fixed lines, tier 0 only

2,304 m is 72 × 32: a whole number of pixels at every pixel size (1,152 at 2 m, 768 at 3 m), and its
lines at multiples of 2,304 m fall on pixel edges in every frame, since each origin is a multiple of
72 m. Two cells in a UTM zone therefore cut a region at the same lines. A piece crossing the cell edge
passes or fails the area filter the same in both when it lies within both frames (1 km past each cell);
a block reaching past a frame is cut short there, as a whole region was before. About 1,152 px at 2 m,
between the two sizes measured. Classifying and sieving stay over the whole frame; only making
polygons, and what follows, is per block. Pieces are simplified alone, so where a region leaves a
block line each side may drop its corner differently: slivers of up to the tolerance (1.8 or 2.7 m)
plus a map unit, as between neighbouring classes today.

Tier 0 only: its minimum areas are 2 pixels (8 m² at 2 m, 18 m² at 3 m), so a piece of a region cut
off by a block line and dropped as too small is invisible. Tiers 1–4 drop pieces up to 2,500 m² (tier
1) and 5 ha (tier 4), which a block line could cut off a large region and leave as a visible gap; their
band rasters are 9 to 1,296 times smaller, and no slow tier 1–4 polygon has been seen. Tier 1's cliffs
are made at 2 m, tier 0's size, but sieved at 50 px and kept from 1,200 m², so a cut piece could show;
they stay whole, and the time limit bounds them.

Rejected: simplifying each ring alone (fast, but repairing the result is slower than today); not
keeping topology (still 35 minutes on the largest polygon); blocks for every tier (visible gaps at
tiers 1–4); smaller blocks (more polygons for no need: the slowest polygon at 1,024 px is 7.9 s).

### D2. No recipe bump (owner)

Blocks change a cell's tier 0 bytes, not its look: the pieces meet along straight lines in the same
class, drawn alike. Owner, 2026-12-06: cells already published keep their bytes; only cells built from
now on are cut. So two cells of the same recipe may differ in how their tier 0 is cut. The recipe's
"changing any number here changes the cells" rule gets an exception for the block size, said in
`recipe.py`.

### D3. A process per cell, 60 minutes (owner)

Each cell is built by a child process (`python -u -m slope_extracts.build_cell --one`), started in a
new session; past 60 minutes the parent kills the session's process group (so a running mkgmap goes
too), reports the cell failed and goes on. After any failed child (ended, non-zero, or killed by a
signal, when its own cleanup can't run) the parent removes `<out>/<cell>`, so the artifact never holds
a partial folder. 60 minutes is about 2.7×
the slowest healthy cell; three cells at the limit stay within the job's 300 minutes. A child that
exits non-zero is a failed cell too.

What a job's cells share moves to a job state file the parent hands each child, in a temporary folder
outside `--out` (the artifact may hold only `jobs.txt`, `failed.json` and the job's cells). It is written
whole to a temporary name and renamed, and one that can't be read means no failure recorded: a catalogue that went
unanswered is written there and read by the next cell's process, so "A build job stops asking a
catalogue that failed it" holds as before. The projects probe (`hrdem_probe`, once per process) runs
once per `hrdem` cell instead of once per job: one small request per cell, accepted.

A child is in its own session, so cancelling the job or its 300-minute timeout may leave it running;
GitHub discards the runner after the job, so nothing is left behind.

### D4. Unbuffered output

The build step runs `python -u`, and each cell's child does too, so every line reaches the job log as
it is printed.

### D5. `retry.json`, built last (owner: back of the queue)

The site holds `retry.json`: `{"format": "slope-retry", "version": 1, "cells": [...]}`, covered cell
ids each once in row then column order. The deploy job writes it from the live list: it drops cells
this run built, adds planned cells whose job artifact arrived (its `jobs.txt` checked) without a folder
for them, and drops cells no area covers. A cell whose job left no artifact (a cancelled job) is not
added. The plan job reads it and puts its cells after every other cell it chooses, each group in the
areas' order, before cutting at 48. A listed cell is still retried whenever the plan reaches it.

A run that built no cell deploys when `retry.json` would change, so a cell that fails alone is still
listed; otherwise nothing, as today. Read with a query string past the CDN, at most 1 MiB, its form
checked; one answering 404 (the first run) lists none. The failure isn't read from the artifact's
`failed.json`: the missing folder already says it, and the deploy job needn't trust another file.

Rejected: a `failed` key in the manifest (the reader's contract); counting failures to skip a cell
(owner chose back of the queue).

### D6. Builder's choices (ADRs, learning mode)

Not the owner's, each with an effect someone can see: deploying when only `retry.json` changes (else
a cell failing alone is never listed); failing the plan on a broken `retry.json` rather than ignoring
it (a broken manifest fails it too); its 1 MiB cap (the whole coverage's ids fit in under 100 KB);
reading no `retry.json` without a live manifest (the first-deploy switch reads a placeholder as none);
the check after deploy waiting on `hashes.json` and `retry.json` as well as the manifest (a deploy
changing only them leaves the manifest as it was); not checking `/retry.json`'s `hashes.json` entry on
read-back (it is rewritten, never kept, and read only to be merged; checking it would fail a deploy that
reads files of two deployments, for no gain).

## Risks / Trade-offs

- A cell that fails for a passing reason (a catalogue down) waits behind every other cell. Accepted:
  the backlog is drained in days, and the plan reaches it then.
- `retry.json` is one more file and one more read for both jobs; a broken one fails the plan, as a
  broken manifest does.
- Block pieces add about 2 % polygons to tier 0.

## Open Questions

None: the three choices above are the owner's (2026-12-06).
