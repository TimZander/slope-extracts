---
status: accepted
date: 2026-12-05
decision-makers: the owner (tile version confirmed; flat cells answered after the first spec review)
---
# A compiled-tile version, not the recipe, drives rebuilds for tiles; cells with no polygon need none

## Context and Problem Statement

About 4,106 cells were published before tiles. Each needs a tile, and later changes to the tile's form
need a way to rebuild without claiming the geometry changed. The first spec review counted 2,358 of the
4,106 with polygons in `t0-3m` or `t1-4`; the rest would rebuild only to record "no tile".

## Considered Options

- A `tile.version` (`TILE_VERSION`, 1) in the entry; the plan rebuilds a cell whose entry has no tile of
  the current version
- Bump `RECIPE`
- Compile tiles from the live layer files in a separate job, without re-reading elevation
- For cells with no polygon: skip them; rebuild every cell without `tile`

## Decision Outcome

Chosen: **a tile version** (owner, confirmed 2026-12-05), and **cells whose `t0-3m` and `t1-4` count no
polygon need no tile, whatever their `tile`** (owner, 2026-12-05). The plan's existing rebuild path is
reused, so no new job reads live files; rebuilding re-reads elevation (about 10 minutes a cell).

### Consequences

- Good, because the backfill is about 2,358 cells, about 49 runs of 48, not about 86.
- Good, because a later tile change is one number.
- Bad, because the backfill re-reads elevation for every cell with polygons, interleaved with new cells
  in the plan's area order.
