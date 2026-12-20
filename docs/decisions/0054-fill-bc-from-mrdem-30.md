---
status: accepted
date: 2026-12-20
decision-makers: the owner ("fill BC with MRDEM"; MRDEM-30, cubic, `dem30m`, `t0-2m` left out for fill-only cells, BC-only rebuild, the credit; relayed by the orchestrating session); Claude (one fixed URL, the 60 s timeout, a failed read failing the cell, the recipe rule)
---
# Fill British Columbia's lidar gaps from NRCan's MRDEM-30, labelled `dem30m`; rebuild only BC

Supersedes [0036](0036-no-lidar-no-data-in-canada.md).

## Context and Problem Statement

Under ADR 0036, BC cells with no lidar are empty: 1,704 of the 2,376 live BC cells on 2026-12-20, with
lidar on 9.6 % of BC's cell area. Most of BC's mountains, the Adamants and Selkirks included, show no
slope at all. The owner's bar is CalTopo's shading there: present everywhere, but not very detailed.
CalTopo says it uses "lower elevation data, 10–30 m" outside its 1 m lidar. Its Canadian source isn't
confirmed, but its shading over the Adamants looks like a 20–30 m DEM.

An evaluation on 2026-12-20 looked at the free DEMs. None is ~10 m and freely redistributable for
southern BC, so every fill is 20–30 m. Each fill was compared with lidar on the tier-0 3 m grid; the
figures are the fill's area as a share of lidar's in each band:

| Coast Mountains cell `197_-491` (380 km² of lidar) | 30–35° | 35–45° | 45–50° | 50–60° | 60°+ | same band |
|---|---|---|---|---|---|---|
| MRDEM-30, bilinear | 99 % | 93 % | 92 % | 59 % | 8 % | 77 % |
| MRDEM-30, cubic | 98 % | 94 % | 99 % | 72 % | 16 % | 77 % |
| CDEM (~20 m) | 90 % | 94 % | 111 % | 70 % | 19 % | 75 % |
| Copernicus GLO-30 | 102 % | 93 % | 89 % | 59 % | 17 % | 75 % |
| *Colorado `158_-425`, the US 10 m fill, for comparison* | 91 % | 94 % | 102 % | 84 % | 51 % | 92 % |

Of the lidar's ≥45° pixels, MRDEM-30 cubic marks 47 % as ≥45°, and 69 % of the pixels it marks ≥45° are
≥45° in lidar. Over lidar pixels, MRDEM-30 is lidar resampled to 30 m, which is its best case. Off lidar
it is derived from Copernicus, so expect results nearer GLO-30's.

In the Adamant cell `206_-472`, which has no lidar, MRDEM-30 cubic shows 71 km² at 30–35°, 92 km² at
35–45°, 30 km² at 45°+ and 1.2 km² at 60°+ (494 km² in all). 45°+ survives on the faces; cliffs mostly
don't.

## Considered Options

- Fill source: MRDEM-30 DTM; CDEM; Copernicus GLO-30; ALOS AW3D30 or BC TRIM 25 m (not trialled; in BC,
  CDEM is TRIM); leave the gaps empty (ADR 0036).
- Resampling: bilinear (as the US 10 m fill) or cubic.
- The label: reuse `dem10m`, or add `dem30m`.
- `t0-2m` of a cell with no lidar: build it, or leave it out with the existing marker.
- Rebuilding: a shared `RECIPE` bump, or a recipe per source.

## Decision Outcome

Chosen (the owner):
- **MRDEM-30 DTM, cubic.** It has the same licence (OGL – Canada) and host as HRDEM, and the same
  vertical datum (CGVD2013), so there is no step at lidar edges. It is bare earth and still maintained.
  CDEM is legacy, and more of its extra steep area is wrong. GLO-30 is a surface model on another
  datum. Cubic keeps 5–10 points more of the ≥45° area at about the same precision.
- **`dem30m`**, a fourth `sources` fraction on `hrdem` cells, with `dem10m` kept at 0. Reusing
  `dem10m` would call 30 m data 10 m. The key is optional, so older entries stay valid, and the
  manifest stays version 2.
- **`t0-2m` left out** (the ADR 0013 marker) on an `hrdem` cell with no lidar pixel: from 30 m data
  the 2 m bands only repeat `t0-3m`'s. This saves about 1,700 files. A cell with no polygon keeps
  `t0-2m` empty instead.
- **A recipe per source**: `recipe.SOURCE_RECIPE` gives `hrdem` 3, while the shared `RECIPE` stays 2.
  So only BC rebuilds, not about 4,000 US cells.
- **The credit**: "NRCan HRDEM and MRDEM, contains information licensed under the Open Government
  Licence – Canada", in `attribution` and `LICENSE.txt`.

Chosen (Claude):
- **One fixed URL** (`mrdem-30-dtm.tif` on `canelevation-dem`), never a catalogue's answer. Each
  request times out after 60 s with the usual retries. Unlike the US 10 m tiles, it isn't dropped
  when a HEAD request fails: a read that fails fails the cell, which keeps its files, rather than
  publishing it empty.
- **A source's current recipe is the greater** of the shared recipe and its own, so a later shared bump
  also rebuilds BC.
- **The Vancouver probe stays** before a cell is built without lidar. Otherwise a catalogue outage
  would replace lidar cells with 30 m ones.

### Consequences

- Good, because every BC cell MRDEM-30 covers now shows slope, and 45°+ faces survive, at about the
  level of the CalTopo shading the owner accepted.
- Good, because entries say where the data is 30 m (`dem30m`), so the app can show that.
- Bad, because 50–60° is thinned and 60°+ mostly lost off lidar, and band edges are smooth at the 30 m
  scale: the fill is coarser than lidar and than the US 10 m fill.
- Bad, because it is a contract change for garmin-map's reader: the extra key, recipe 3 beside 2,
  left-out `t0-2m` markers on many cells, and the attribution text. Rebuilt BC cells are not
  published (the PR doesn't merge) until the reader is confirmed to accept them.
- Cost: all 2,376 BC cells rebuild, 48 per run, about 50 runs. That is an estimated 100 runner-hours,
  free on this public repository. The site grows by about 3–6 GB, and from about 9,100 files to
  about 14,000 of its 19,000 limit.
- A real cell with no lidar (`206_-472`): 106 s, 4.3 GB peak, 4.7 MB with its tile, measured in the
  evaluation (bilinear); `docs/measurements.md` has this change's builds.
