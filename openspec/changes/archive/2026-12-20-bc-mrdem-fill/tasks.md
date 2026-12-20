# Tasks

## 1. Recipe per source

- [x] 1.1 Tests (failing first) for "Each elevation source has its current recipe": an `hrdem` cell's entry names the `hrdem` recipe; the plan rebuilds a BC cell at the old recipe and not a Colorado one; a later shared bump above `hrdem`'s rebuilds BC too. Verify: `python -m pytest -q tests -k recipe`
- [x] 1.2 `recipe.SOURCE_RECIPE` and `recipe.current(source)`; `build_cell` and `site.plan` use them. Verify: 1.1 passes

## 2. Entry sources and the 2 m rule

- [x] 2.1 Tests (failing first) for "An entry's sources are lidar, dem10m and none, and dem30m on an hrdem cell" (both forms kept, another key refused, whatever the source; also "A built cell's entry gives its build and its layers") and "A run builds missing and stale cells, at most 48" (the `hrdem`-only left-out exception). Verify: pytest
- [x] 2.2 `site.validate_entry` and `manifest_entry` accept and copy the optional `dem30m`; `site.plan` excepts such cells. Verify: 2.1 passes

## 3. The MRDEM-30 fill

- [x] 3.1 Tests (failing first) on a synthetic DEM for "An hrdem cell fails when MRDEM-30 can't be read", "An oversize 2 m layer is left out of its cell" (the whole no-lidar exception), "Elevation in an hrdem area comes from NRCan lidar, then MRDEM-30", "An hrdem entry records its MRDEM-30 share and its projects", "An hrdem cell with no lidar project is built from MRDEM-30 alone", "An hrdem cell with no lidar leaves out its 2 m layer" and "The catalogue must answer before a cell is built without lidar". Verify: pytest
- [x] 3.2 `sources.MRDEM_DTM`, cubic fill in `dem.elevation_2m`, `build_cell` hrdem branch fills, records `dem30m`, leaves `t0-2m` out when no lidar pixel (counted, not the rounded fraction) and `t0-3m` has polygons; MRDEM read with a 60 s HTTP timeout and no HEAD filter; `_write_empty` removed. Rewrite (not delete) the tests of the removed requirements (`none` 0.7, the empty no-project cell) into tests of their replacements; the cone test stays a `3dep` build (recipe 2). Verify: 3.1 passes, whole suite green

## 4. Credit

- [x] 4.1 Tests (failing first) for "The site carries its sources notice": MRDEM in `LICENSE.txt` and `attribution`. Verify: pytest
- [x] 4.2 `site.ATTRIBUTION`, `license_text`, README and module docstrings. Verify: 4.1 passes

## 5. Record and review

- [x] 5.1 ADR superseding 0036 (owner's decision, trial numbers, the contract), ADR 0036 marked superseded, index updated. Verify: files exist, README lists it
- [x] 5.2 Two real cells built locally (one with no lidar, one partly lidar: the larger read, against memory and the 60-minute limit), numbers in `docs/measurements.md`. Verify: entries show `dem30m`, the first with `t0-2m` left out
- [x] 5.3 Attack test of the deploy job's entry check: `dem30m` as NaN, `true`, a string, an object, 1.5, -0.1, without `dem10m`, with a fifth key; each refused (tests in `tests/`). Verify: pytest
- [x] 5.4 Conformance review and `/security-review` (the deploy job's entry check changes). Verify: findings routed or none
