# slope-extracts

Slope-angle shading cells for [garmin-map](https://maps.timzander.com)'s slope layer, computed from the
USGS 3D Elevation Program (3DEP) in the United States and Natural Resources Canada's HRDEM lidar and
MRDEM-30 in Canada, and published as a static site at <https://slope.timzander.com>.

- **What it builds:** `openspec/specs/slope-extract` (the spec), `docs/decisions/` (why).
- **How:** `.github/workflows/build.yml` runs every 15 minutes, one run at a time, so runs follow one
  another (and by hand). It reads the live site past its CDN cache (reading the manifest and tile indexes again, 20 s apart and at
  most 6 more times, when they disagree just after a deployment), and builds the covered cells
  the site lacks, built with an older recipe than its source's (`recipe.current`), or without its current compiled tile, at most 48 per run,
  three per job:
  - `areas.json` lists named areas (Colorado, British Columbia, Wyoming, Utah, Idaho), each with its elevation `source`
    (`3dep` or `hrdem`) and one or more boxes; the coverage is every 0.25° cell a box
    overlaps, each cell built and stored once however many areas cover it.
  - Each build job reads 3DEP 1 m lidar (the ~10 m DEM where lidar has a gap) as a 2 m mosaic, or, in
    an `hrdem` area, NRCan's HRDEM 1 m mosaic, found through NRCan's STAC catalogue, and NRCan's
    MRDEM-30 (30 m, cubic) where lidar has a gap; a cell no lidar project meets reads MRDEM-30 alone. The
    entry's `sources` give each one's share (`dem30m` for MRDEM-30), and an `hrdem` cell with no lidar
    leaves out its `t0-2m` (`bytes` 0, tier `0` counted at 0), which from 30 m would only repeat `t0-3m`.
  - It classifies slope into the bands and zoom tiers in `slope_extracts/recipe.py` (tier 0, the closest
    zoom: `27`, `30`, `32`, `35`–45°, `45`, `50` (50°+, under the cliffs) and cliffs `60`, since recipe 2), and writes up to
    three gzip JSON files per cell at `cells/<cell>/<layer>.json.gz`; a layer with no polygon gets no
    file (its entry: `bytes` 0, `tiers` `{}`). A cell with a file too large to publish (over 20 MiB of
    gzip or 64 MiB of JSON) is split into its four 0.125° quarters, at
    `cells/<cell>/<quarter>/<layer>.json.gz`; a quarter's `t0-2m` still too large is left out (`bytes`
    0, tier `0` counted at 0). Tier 0's polygons are made per 2,304 m block, at multiples of 2,304 m
    on the UTM grid, so no slope region becomes one polygon of millions of points; tiers 1–4 stay whole.
  - Each cell is built in a process of its own and ended after 60 minutes; it then fails and keeps its
    previous files. Cells that failed are listed in `retry.json` and the plan builds them after every
    other cell.
  - Each cell with polygons in `t0-3m` or `t1-4` also gets a compiled Garmin tile,
    `cells/<cell>/tile.img`: those layers (a split cell's quarters merged) as a transparent, unlabelled
    polygon map compiled by the vendored mkgmap r4923 (`tools/mkgmap/`, every jar's SHA-256 checked
    before each compile; `slope_extracts/tile.py`) on the runner's Java. Its map number is `7`, the
    row + 360 in three digits and the column + 720 in four. The entry's `tile` gives its `bytes` (0
    for none: no polygons, or mkgmap rejected it, or it is over 20 MiB) and its `version`; the plan
    builds a cell again when its tile is of another version.
  - The site is indexed by 2° tiles of 64 cells: `manifest.json` (version 2) lists each tile's counts,
    cell masks and index size, and the areas; `tiles/<tile>/index.json` holds its cells' entries and
    `tiles/<tile>/overview.json.gz` their tier 4, the app's zoomed-out view.
  - A deploy job checks the cells, reads back from the live site only what it needs (each kept cell's
    `t1-4`, for the tile overviews, and `retry.json`), and writes `hashes.json`: every file's Pages hash. It then creates
    a Pages deployment from that manifest of hashes, uploading only the files Cloudflare lacks
    (`deploy/pages.mjs`), so a deploy's time and disk grow with its new cells, not the site.
- **Setup:** `docs/setup.md` (Cloudflare project, token, Environment, then `BUILD_ENABLED`).
- **Locally:** `python -m venv .venv && .venv/bin/pip install -r requirements.in && .venv/bin/python -m
  pytest -q tests`. Build a real cell with `.venv/bin/python -m slope_extracts.build_cell 158_-425 --out
  out/`.

Elevation data: U.S. Geological Survey, 3D Elevation Program, public domain. The code is MIT-licensed.
