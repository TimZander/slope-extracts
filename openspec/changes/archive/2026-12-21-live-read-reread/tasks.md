# Tasks

## 1. Re-read on a mismatch

- [x] 1.1 Tests (failing first) for "A live site caught mid-deployment is read again" and the modified "The live manifest is checked, with its tile indexes": a fake site answers a tile index, or the manifest, a version behind for the first read(s). Cover: the second read passes; a lasting mismatch fails after 7 reads, 20 s apart (sleep recorded, not slept); a cell outside its tile, and an index over 4 MiB, fail at once with no sleep; a re-read whose manifest answers 404 fails (not None); `keep` holds the passing read's bytes. Verify: `python -m pytest -q tests -k reread`
- [x] 1.2 `publish.fetch_live`: on a size mismatch only, sleep `LIVE_REREAD_WAIT` (20 s) and read the manifest and every tile index again, at most `LIVE_REREADS` (6) more times; `keep` is filled from the read that passed. Verify: 1.1 passes, whole suite green

## 2. The check once deployed

- [x] 2.1 Tests (failing first) for "The check once deployed reads again a manifest that isn't the one deployed" and the modified "The deploy job checks the live site once deployed": the read made with the tile indexes answers the earlier manifest once (passes on the deployed one), or every time (fails naming `manifest.json`, without checking the earlier deployment); a tile index stale past the bounds still fails naming it. Verify: pytest
- [x] 2.2 `publish.verify_live` passes the deployed manifest bytes to `fetch_live`, which counts another manifest as a mismatch. Verify: 2.1 passes

## 3. Attack test and record

- [x] 3.1 Attack test: a hostile live site cannot use the re-read to pass a bad snapshot or to stall a job past the bounds (a malformed index still fails at once; endless mismatches fail after 7 reads; an index that grows over 4 MiB on a re-read fails at that read). Verify: pytest
- [x] 3.2 ADR (next free number) for the bounds and the whole-snapshot re-read; index in `docs/decisions/README.md`. Verify: file and index line exist
