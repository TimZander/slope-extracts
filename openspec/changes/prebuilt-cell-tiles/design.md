# Design: prebuilt-cell-tiles

## Context

- See proposal.md for why. The spike (2026-12-05) compiled live cells with mkgmap r4923: 2.4–8.9 MB
  per tile, 2.5–8.7 s and about 1 GB resident memory per cell.
- The reader joins compiled tiles with its own TYP and the user's map. It styles slope polygons by type
  code: the codes below are the ones its TYP already defines, per tier and class. The tile carries no
  colour, only geometry and codes.
- Cells hold rings as 24-bit map units (360/2^24 degrees), the first point absolute, then
  differences. The writer turns them back into degrees.
- The build job runs on `ubuntu-24.04`, whose image ships Java 17 at `JAVA_HOME_17_X64`. The workflow
  allows only GitHub's checkout, upload-artifact and download-artifact actions, so no setup-java.
- Places the deploy job refuses an extra file today: `publish.read_artifacts` (`MAX_FILE_BYTES`
  20 MiB), `check_cell_bytes`, `deploy/check_cell.py`, and `deploy/pages.mjs` (`CELL_FILE`, `TYPES`).
- The site holds about 7,000 files; one tile per cell with polygons adds about 2,300 (limit 19,000).

## Goals / Non-Goals

**Goals:** a tile per cell the reader can download and join as it is; nothing in the tile the
reader's watch styling doesn't already expect; the deploy job refusing anything but a Garmin IMG of
the size the entry gives.

**Non-Goals:** the reader's change to use the tiles; a tile of `t0-2m`; labels, a TYP or a
`gmapsupp` in the tile; joining tiles here; byte-for-byte reproducible tiles.

## Decisions

### The owner's (2026-12-05)

1. **Vendor the mkgmap jars**, r4923 plus `fastutil-6.5.15-mkg.1b` (Apache-2.0), `osmpbf-1.3.3`
   (LGPL-3) and `protobuf-java-2.5.0` (BSD-3), in `tools/mkgmap/`, their SHA-256 pinned and checked
   before each compile, with the licence texts and a NOTICE giving their source (mkgmap: svn revision
   4923 of `http://svn.mkgmap.org.uk/mkgmap/trunk`, mirrored at github.com/openstreetmap/mkgmap;
   OSM-binary tag v1.3.3). They are the jars the reader runs, so a tile compiles as the reader's own
   would. Rejected: downloading mkgmap in the job (another host to trust per run), building it from
   source (a toolchain for one jar).
2. **`tile.img` is exempt from "the same cell builds to the same bytes"**: mkgmap writes the time of
   the compile into it. It is checked by structure instead: `DSKIMG` at offset 0x10, at most 20 MiB,
   exactly the entry's `bytes`. Rejected: patching the timestamps out (an edit inside a format we
   don't own).
3. **No hole joining:** each ring is its own `Data` line and mkgmap cuts the holes. The reader joins
   holes before its own compile to save phone time; here compile time is cheap.
4. **Tiles are published as soon as the change merges.** The reader's use of them waits for its own
   watch test of a map joined from many tiles.

### Claude's

5. **Tile version, not recipe:** `tile.version` (starting at 1, `TILE_VERSION` in the code) changes
   when the tile's form changes, so the plan rebuilds cells for a tile change without a recipe bump
   that would claim the geometry changed. Rebuilding re-reads elevation (about 10 minutes a cell)
   rather than compiling from the live layer files: the plan and build jobs stay as they are, and a
   rebuild is what the plan already knows how to schedule. Cost: about 49 runs of 48 cells before new
   cells are reached, on a public repository's free minutes.
6. **`tile` sits at the cell level of an entry**, whole or split, never inside a quarter: one tile per
   cell, and the reader refuses unknown keys inside a quarter's entry but not on a cell's.
7. **`bytes` 0 means no tile**: a cell whose `t0-3m` and `t1-4` hold no polygon has no tile and no
   file, as an empty layer has none. A tile index entry may lack `tile` (cells built before this
   change, until rebuilt); a build job's entry must have it.
8. **A tile over 20 MiB, or a failed compile, fails the cell**, which keeps its previous files: the
   same as a quarter's `t0-3m` or `t1-4` over a limit. The spike's largest was 8.9 MB.
9. **The tile's map number is `7RRRCCCC`**: `7`, the cell's row + 360 in three digits, its column +
   720 in four. Unique per cell, eight digits as mkgmap requires, and computable by the reader, which
   must stage a tile as `<map number>.img` to join it.
10. **mkgmap options, from the spike:** `--mapname`, `--description="Slope <cell>"`,
    `--family-id=65300`, `--product-id=1`, `--series-name=slope-shading`, `--family-name="Custom
    Maps"`, `--draw-priority=31`, `--add-pois-to-areas`,
    `--index`, `--remove-short-arcs`, `--code-page=1252`. No TYP, no `--gmapsupp`. Transparency is the Polish header's `Transparent=Y`.
11. **Java is the runner's**, `$JAVA_HOME_17_X64/bin/java`, unpinned: it runs vendored, hash-checked
    jars on files the job wrote itself, and a runner-image change would show as a failed compile.
12. **The tile check is the cell-file check for `tile.img`**: wherever the deploy job checks a cell's
    files (artifact, read-back, re-upload of a kept file Cloudflare lacks), a tile is checked by
    structure and size, so those requirements don't change.

## Open questions

1. **`--product-version`** (the Map Version a watch shows). Assumption: the ISO week of the cell's
   `built` date, `YY × 100 + week`, as the reader numbers its own maps. The spike used a fixed value.
2. **`--area-name`**. The reader passes a marker there for its own maps; a tile has no need of it.
   Assumption: not passed.

## Risks

- **Rebuild wave**: every published cell is built again; a failure common to all (for example Java
  missing on the runner) fails every job. The first run after merge shows it.
- **mkgmap memory**: about 1 GB per compile, one at a time, on a 16 GB runner.
- **A tile the reader can't join** would only show in the reader's change; the structure check proves
  an IMG, not a good map. The reader's own tests compile and join a published tile.
