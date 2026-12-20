# Design

## Context

See proposal.md for why. Today an `hrdem` cell reads the HRDEM 1 m mosaic only, and a cell no lidar
project meets is written empty without a raster read (ADR 0036, 0037). `3dep` cells already fill lidar
gaps from the 10 m DEM through `dem.elevation_2m`'s second source list, bilinear. The entry's `sources`
is checked as exactly `{lidar, dem10m, none}` by the deploy job and the live tile-index check, and the
plan rebuilds any cell whose `recipe` differs from the one global `recipe.RECIPE`.

The evaluation of 2026-12-20 (trial code outside the repository) measured, on the tier-0 3 m grid:
- Coast Mountains cell `197_-491` (380 km² of lidar): MRDEM-30 cubic kept 98 % of the lidar's 30–35°
  area, 94 % of 35–45°, 99 % of 45–50°, 72 % of 50–60° and 16 % of 60°+ (bilinear: 99/93/92/59/8 %).
- Adamant cell `206_-472` (no lidar): MRDEM-30 cubic gives 71 km² at 30–35°, 92 km² at 35–45°, 30 km²
  at 45°+; a real build took 106 s and 4.3 GB and wrote 4.7 MB with its tile.

## Goals / Non-Goals

**Goals:** fill every BC pixel without lidar; say so honestly in the entry; rebuild only BC.

**Non-Goals:** a fill for `3dep` cells other than the 10 m DEM; marking fill pixels per polygon (the
entry's fractions are the only signal); changing the cell format, the manifest version or the workflow.

## Decisions

- **MRDEM-30 DTM over CDEM and Copernicus GLO-30.** Same licence and host as HRDEM, same vertical datum
  (CGVD2013, no seam at lidar edges), bare earth, maintained; CDEM is legacy and its extra steep area was
  less often right; GLO-30 is a surface model on another datum.
- **Cubic resampling** for the MRDEM fill (bilinear stays for the US 10 m fill): it kept 5–10 points
  more of the ≥45° area at about the same precision.
- **One fixed URL, no catalogue lookup.** MRDEM-30 is one COG for all of Canada; a constant on the
  already trusted host adds nothing a catalogue answer could steer.
- **`dem30m` as a fourth fraction, `dem10m` kept at 0** rather than reusing `dem10m` (it would call
  30 m data 10 m) or renaming keys (every old entry would break). Optional, so entries built before stay
  valid without a manifest version bump.
- **`t0-2m` left out with the existing marker** for `hrdem` cells with no lidar pixel: from 30 m data the
  2 m bands equal the 3 m ones, and the marker already tells a reader to use `t0-3m`. The plan's
  "rebuild a whole cell with `t0-2m` left out" rule (meant for oversize layers) excepts these cells.
  Cells with any lidar keep `t0-2m`. `3dep` cells are unchanged.
- **A recipe per source** (`recipe.SOURCE_RECIPE`, `hrdem` 3 over the shared `RECIPE` 2) rather than a
  global bump, which would rebuild ~4,000 US cells for nothing. A later shared bump must exceed every
  per-source number; `recipe.py` says so.
- **An unreadable MRDEM fails the cell.** The US fill drops a 10 m tile that fails a HEAD request;
  BC's one MRDEM file is read without that filter, so an outage fails cells (keeping their files)
  instead of publishing them empty.
- **MRDEM requests time out after 60 s** (GDAL's HTTP timeout, for that read only, with the usual
  retries), so a hung MRDEM fails a cell in minutes rather than at the 60-minute cell limit; the
  US reads keep their settings.
- **The no-project cell still runs the Vancouver probe** before it is built without lidar: an outage that
  empties the projects search would otherwise replace good lidar cells with 30 m ones.

## Risks / Trade-offs

- [The garmin-map reader rejects `dem30m`, recipe 3 or the new attribution] → The PR doesn't merge until
  the orchestrator confirms the reader accepts them; merging is what starts the rebuild.
- [30 m shading looks like lidar shading] → `sources` says `dem30m`; how the app shows that is
  garmin-map's call.
- [Site file count] → about 9,100 files now, about 14,000 after BC (19,000 limit); `t0-2m` left out
  saves about 1,700.
- [MRDEM nodata over sea] → counted as `none`; an all-sea cell is empty, as before.

## Migration Plan

Merge once the reader is confirmed; the next runs rebuild all of BC's 2,376 cells (recipe 2 → 3, the
55 full-lidar cells too, whose bytes don't change), 48 per run,
about 50 runs. Rollback: not a revert (live entries holding `dem30m` would then fail the reverted check
and stop every run); instead keep the `dem30m`-tolerant check and per-source recipe, turn the fill off,
and raise `hrdem`'s recipe so BC rebuilds without it.

## Owner decisions and open questions

The owner decided, relayed by the orchestrating session on 2026-12-20: fill BC from MRDEM-30, cubic,
only where no lidar covers a pixel; label it `dem30m` rather than reuse `dem10m`; leave `t0-2m` out for
fill-only cells "if the contract allows"; rebuild only BC, not through a shared recipe bump; credit
MRDEM under the Open Government Licence – Canada. These are recorded in this change's ADR.

Open: whether garmin-map's reader already accepts the extra `sources` key, recipe numbers differing by
source, many left-out `t0-2m` markers and the new attribution text. Assumption: it does, or is changed
first; the PR does not merge until the orchestrator confirms.
