# Tasks: prebuilt-cell-tiles

## 1. Tests first

- [x] 1.1 Tests for every new and changed scenario, seen to fail: the Polish writer (levels, codes, rings, degrees), the map number and mkgmap options, the jar check, a tile per cell (whole, split, flat), a rejected or oversize compile (left out), a hung compile (ended at 10 minutes, the cell fails), the entry's `tile`, the plan's tile-version rule, the artifact and read-back tile checks, the file count, the content type
- [x] 1.2 Attack tests on the deploy checks: a `tile.img` that is HTML, a link, the wrong size, over 20 MiB, in a quarter folder, without its entry's bytes, missing; an entry without `tile` or with extra keys in it
- [x] 1.3 One test compiles a small synthetic cell with the vendored mkgmap (skipped where Java is missing) and checks the IMG

## 2. Code

- [x] 2.1 `tools/mkgmap/`: mkgmap r4923 and its three library jars, licence texts, NOTICE; the pinned SHA-256s
- [x] 2.2 New tile module (build job only): the Polish writer, the jar check, the mkgmap call with its options, `-Xmx6g` and a 10-minute limit, `TILE_VERSION`; compile the largest split cell once to confirm it fits
- [x] 2.3 `build_cell.py`: compile the tile after the layers (whole or split), write `tile.img` and the entry's `tile`; a hung compile (over 10 minutes) or a jar mismatch fails the cell; a rejected or oversize tile is left out with a warning
- [x] 2.4 `site.py`: `tile` in the entry check and `manifest_entry`, the plan's tile-version rule, the tile in `files_of`
- [x] 2.5 `publish.py`, `deploy/check_cell.py`: the artifact's and read-back tile checks
- [x] 2.6 `deploy/pages.mjs`: `tile.img` as a cell file, `application/octet-stream`
- [x] 2.7 `.github/workflows/build.yml`: Java for the build job (the runner's), no new action or input

## 3. Reviews

- [ ] 3.1 `/security-review` on the diff, and the attack tests of 1.2 run and refused
- [ ] 3.2 `/sdd:conformance-review prebuilt-cell-tiles`

## 4. Records

- [x] 4.1 ADRs from 0041: the owner's four decisions, the answers to the design's open questions, and how the change was run (learning mode); lessons in `docs/lessons.md` where something surprised
- [x] 4.2 README: the tile, its options and the vendored mkgmap
- [ ] 4.3 The reader's change to download and join the tiles — not done: it belongs to the reader's own repository and waits for its watch test
