# Tasks: slow-cell-guards

## 1. Tests first

- [x] 1.1 Tests for every new and changed scenario, seen to fail: tier 0 cut at block lines (a region across a line, neighbouring cells alike, tiers 1–4 whole); a cell ended at 60 minutes with its child processes, a child that fails, the job going on; the build step's `-u`; `retry.json` written (a cell fails, a listed cell builds, no artifact, an uncovered cell), read (404, its form, attack inputs), deployed alone when it changes, its header and hash; the plan's order; the catalogue failure carried between cells; the check after a deploy changing only `retry.json`
- [x] 1.2 Attack tests on the `retry.json` read: an id with `/` or `..`, a non-string, a duplicate, extra keys, another format or version, over 1 MiB, an answer other than 200 or 404

## 2. Code

- [x] 2.1 `recipe.py`: the block size, and its exception to the bump rule; `classes.py`: tier 0 made per block at fixed lines
- [x] 2.2 `build_cell.py`: a process per cell (`--one`), started in a new session, killed with its group at 60 minutes, its partial folder removed; `python -u`; the job state file carrying a catalogue failure to the next cell
- [x] 2.3 `site.py`: `retry.json`'s form and check, its header, the plan's order; `publish.py`: read it (plan and deploy), write it, deploy when only it changes, hash it
- [x] 2.3b `publish.py` live check: wait until `manifest.json`, `hashes.json` and `retry.json` are the ones deployed
- [x] 2.4 `.github/workflows/build.yml`: `python -u` in the build step; no other change
- [x] 2.5 Build `157_-441` and `157_-442` here with the change: times, polygon counts, and the tiles compile (ADR 0053: 1,510 s and 666 s, both tiles compiled)

## 3. Reviews

- [x] 3.1 `/security-review` on the diff, and the attack tests of 1.2 run and refused
- [x] 3.2 `/sdd:conformance-review slow-cell-guards`

## 4. Records

- [x] 4.1 ADRs from 0049: the owner's three decisions (no recipe bump, 60 minutes, back of the queue), the block size and tier 0 only, `retry.json`, how the change was run (learning mode); lessons in `docs/lessons.md`
- [x] 4.2 README: blocks, the time limit, `retry.json`
