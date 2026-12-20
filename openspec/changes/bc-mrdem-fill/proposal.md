# Proposal: fill British Columbia from NRCan's MRDEM-30 where it has no lidar

## Why

About 90 % of British Columbia has no lidar, so 1,704 of its 2,376 cells are built empty (ADR 0036)
and most of BC shows no slope at all, the Adamants and Selkirks included. The owner has now decided to
fill those gaps from NRCan's 30 m MRDEM ("fill BC with MRDEM", 2026-12-20), accepting coarser shading
there ("CalTopo has slope shading for this area, just may not be super detailed"). An evaluation on
2026-12-20 found no free, redistributable ~10 m DEM for BC, and MRDEM-30 to be the best 20–30 m one.

## What Changes

- An `hrdem` cell's pixels that no lidar covers take NRCan's MRDEM-30 DTM, cubic-resampled, the way
  a `3dep` cell's take the 10 m DEM. Only one fixed MRDEM URL is read.
- An `hrdem` cell no lidar project meets is no longer built empty: it reads no mosaic tile but is
  built from MRDEM alone. The catalogue checks before such a cell is built stay.
- A cell entry's `sources` gains a fourth fraction, `dem30m`, on `hrdem` cells built from now on
  (`dem10m` stays, 0 there). Entries without it stay valid. Manifest version 2 and cell format 1
  are unchanged.
- An `hrdem` cell with no lidar pixel leaves out its `t0-2m` layer with the existing left-out marker,
  and the plan doesn't rebuild it for that.
- The current recipe becomes per source: `hrdem` cells move to recipe 3, `3dep` cells stay at 2, so
  only BC rebuilds.
- `LICENSE.txt` and the manifest's `attribution` credit NRCan's MRDEM beside HRDEM under the Open
  Government Licence – Canada.
- Supersedes ADR 0036 ("no lidar, no data in Canada").

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `slope-extract`: elevation of `hrdem` cells (fill, entry `sources`), the no-project cell, the
  catalogue checks, the plan's recipe and left-out rules, the entry's fields, the site's notice.

## Impact

- Code: `slope_extracts/sources.py` (MRDEM URL), `dem.py` (fill resampling and fraction),
  `build_cell.py` (hrdem fill, `dem30m`, `t0-2m` left out, recipe per source), `recipe.py`
  (recipe per source), `site.py` (entry validation, manifest entry copy, plan, attribution and
  licence). No workflow change.
- Contract with garmin-map's `slope-layer` spec: an extra `sources` key, recipe numbers differing by
  source, the left-out `t0-2m` marker on many BC cells, and new attribution text. The reader must
  accept these before rebuilt BC cells are published, so this PR waits for that confirmation before it
  merges (merging starts the BC rebuild).
- Rebuild: all 2,376 BC cells (the 55 with full lidar change only their recipe) in about 50 runs; about 3–6 GB more; site files rise from about
  9,100 to about 14,000 of the 19,000 limit.
