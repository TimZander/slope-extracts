# Proposal: prebuilt-cell-tiles

## Why

The reader compiles a cell's slope polygons into a Garmin map tile on the user's phone, with mkgmap
running in the browser. A steep cell takes about a minute or two of the phone's time on every build,
and the same cell compiles to the same map every time. Compiling each cell once here, where it is
built, and publishing the compiled tile beside the cell's layer files lets a reader download a
ready tile instead.

A spike (2026-12-05) compiled cells from the live site with mkgmap r4923, the version the reader
uses: 2.4–8.9 MB per tile, 2.5–8.7 s and about 1 GB of memory per cell on a laptop.

## What Changes

- The build job writes, for every cell whose `t0-3m` or `t1-4` holds a polygon, a Garmin IMG tile
  `cells/<cell>/tile.img`: the cell's tiers 0 (at 3 m) and 1–4 as a transparent, unlabelled polygon
  map, one zoom level per tier, each class on the type code the reader's watch styles already use. A
  split cell gets one tile, its quarters merged. `t0-2m` is never in a tile.
- It compiles the tile with mkgmap r4923 and its three library jars, vendored in `tools/mkgmap/` with
  their licences and a notice pointing to their source, and checks each jar's SHA-256 before every
  compile. Java is the runner's own.
- A cell's entry gains `tile`: `bytes` (0 for no tile) and `version`. The plan builds again every cell
  with polygons whose entry has no tile of the current tile version, so the cells already published
  get their tiles over the following runs, 48 at a time. A tile mkgmap rejects, or one over 20 MiB, is left out with a warning.
- The deploy job accepts `tile.img` only where the entry gives it bytes, and checks it as a Garmin IMG
  of exactly that size, at most 20 MiB. A tile is exempt from "the same cell builds to the same
  bytes": mkgmap writes the time into it.
- `.img` files are sent as `application/octet-stream`.

## Capabilities

### Modified Capabilities

- `slope-extract`: a built cell also publishes a compiled Garmin tile, listed in its entry.

## Impact

- New: the tile writer (Polish format, written fresh) and the compile step; `tools/mkgmap/` (jars,
  licences, NOTICE).
- `slope_extracts/build_cell.py`, `site.py` (entry, plan, file list), `publish.py` (artifact and
  read-back checks), `deploy/pages.mjs` (content type), `deploy/check_cell.py`, tests, README.
- `.github/workflows/build.yml`: the build job runs Java, which it didn't before. The workflow is
  high-risk: `/security-review` and an attack test on the deploy checks.
- Runs: about 2,360 published cells are built again for their tiles, 48 per run (about 49 runs),
  interleaved with the new cells in the plan's area order. Each build takes about 10 s more.
- The manifest's reader: entries gain `tile`, which a reader that doesn't know it ignores on a cell's
  entry. Using the tiles is the reader's own change, in its own repository.
- The site grows by one file per cell with polygons: about 11,400 files of the 19,000 allowed.
