# Proposal: slow-cell-guards

## Why

Since 2026-12-01 one build job (cells `157_-443`, `157_-442`, `157_-441`) has run into the job's
5-hour limit on every run, with nothing in its log. The other jobs still publish, but every run plans
that job first and loses one of its 16 job slots for 5 hours.

Rebuilt here, the job's first two cells take 7 and 22 minutes; `157_-441` ran past 80 minutes before
the test was stopped, its memory flat. Its tier 0 2 m layer holds one 35–45° region of about 100 km²:
one polygon of 5.5 million points with 263,000 holes. Simplifying it took 35 minutes without keeping
topology, and the build keeps topology, which is slower still. Simplifying each ring alone takes 6 s,
but the result isn't valid, and repairing it ran past 15 minutes.

Made in square blocks of about 2 km, the same layer takes 252 s, its slowest polygon 7.9 s, with 2 %
more polygons and 0.2 % more points. Nothing in the log showed any of this: Python held its output
until the job was killed.

## What Changes

- Tier 0's polygons (bands at 3 m and 2 m, and the cliffs) are made block by block: square blocks of
  2,304 m whose edges lie at multiples of 2,304 m on the cell's UTM grid, so neighbouring cells cut a
  region at the same lines. Tiers 1–4 stay whole. No recipe bump: cells already published keep their
  bytes (owner).
- Each cell is built in its own process, ended after 60 minutes with everything it started; the cell
  fails, keeps its previous files, and the job goes on (owner).
- The build step runs Python unbuffered, so the log shows where a cell was when it stopped.
- The site gains `retry.json`, the cells whose build failed. The plan builds them after every other
  cell it chooses (owner: "back of the queue"); they are still retried. A run whose only news is a
  newly failed cell deploys, so the list is kept.

## Capabilities

### Modified Capabilities

- `slope-extract`: tier 0 is made in blocks; a cell's build has a time limit; failed cells are listed
  on the site and built last.

## Impact

- `slope_extracts/classes.py` (blocks), `recipe.py` (the block size), `build_cell.py` (a process per
  cell, its limit), `site.py` (the plan's order, `retry.json`'s form, headers), `publish.py` (reading,
  writing and deploying `retry.json`), `.github/workflows/build.yml` (unbuffered Python). The build
  workflow is high-risk: `/security-review` and an attack test.
- No change to the cell files' form, the manifest, tile indexes or the reader's contract. Cells built
  from now on have more, smaller tier 0 polygons than cells built before.
