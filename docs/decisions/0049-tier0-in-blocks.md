---
status: accepted
date: 2026-12-06
decision-makers: Claude (block size, tier 0 only); the owner chose to fix the hang this way
---
# Tier 0's polygons are made in 2,304 m blocks at fixed lines; tiers 1–4 stay whole

## Context and Problem Statement

From 2026-12-01 the build job holding `157_-441` ran into its 5-hour limit on every run. That cell's 2 m tier 0
holds one 35–45° region of about 100 km²: a single polygon of 5,528,507 points and 262,940 holes. Measured on 4
cores (2026-12-06): simplifying it without keeping topology took 2,072 s; the build keeps topology, and ran
past 80 minutes on the cell before the test was stopped, memory flat at 7 GB.

## Considered Options

- Make tier 0's polygons per square block of the class raster, at lines fixed on the UTM grid
- Simplify each ring alone, then repair the polygon
- Simplify without keeping topology
- Blocks for every tier

## Decision Outcome

Chosen: **blocks of 2,304 m, tier 0 only**, classified and sieved over the whole frame first.

| Way | Time (2 m layer) | Slowest polygon | Points |
|---|---|---|---|
| whole (before) | over 80 min (cell) | over 35 min | 21.36 M |
| 2,048 px blocks | 800 s | 105 s | 21.36 M |
| 1,024 px blocks | 252 s | 7.9 s | 21.40 M (+0.2 %) |

2,304 m = 72 × 32 is a whole number of pixels at every pixel size (2, 3, 9, 18, 36, 72 m), and lines at its
multiples fall on pixel edges in every frame, since each origin snaps to 72 m: neighbouring cells in a UTM zone
cut a region at the same lines. About 1,152 px at 2 m, between the sizes measured.

Rejected: ring by ring (6 s to simplify, but invalid, and `make_valid` on it ran past 15 minutes); no topology
(still 35 minutes on the one polygon); every tier (tiers 1–4 drop pieces under 2,500 m² to 5 ha, so a block
line could cut a visible piece off a large region; their band rasters are 9 to 1,296 times smaller). Tier 1's
cliffs are made at 2 m too, but sieved at 50 px and kept from 1,200 m², so they stay whole as well.

### Consequences

- Good, because no tier 0 polygon can span more than a block.
- Bad, because tier 0 has about 2 % more polygons, meeting along straight lines; pieces are simplified alone,
  so slivers of up to the tolerance plus a map unit can appear where a region leaves a line.
