---
status: accepted
date: 2026-12-05
decision-makers: the owner
---
# `tile.img` is exempt from "the same cell builds to the same bytes"; it is checked by structure

## Context and Problem Statement

Every cell file is reproducible: the same DEM builds the same bytes, and the deploy job checks a file's
exact slope-cell form. mkgmap writes the time of the compile into an IMG, so a tile is never
byte-for-byte reproducible, and its form is Garmin's, not ours.

## Considered Options

- Exempt the tile from the same-bytes rule and check it by structure and size
- Patch mkgmap's timestamps out of the IMG after compiling
- Parse the IMG fully in the deploy job

## Decision Outcome

Chosen option: "exempt, check by structure" (owner, 2026-12-05). Wherever the deploy job checks a cell's
files (artifact, read-back, re-upload of a kept file), a `tile.img` must be a regular file of exactly the
entry's `tile.bytes`, at most 20 MiB, with `DSKIMG` at offset 0x10, and be there exactly when the entry
gives it bytes above 0. Patching would be an edit inside a format we don't own; a full parser would be a
large stdlib-only addition to the job that holds the token.

### Consequences

- Good, because the check is a few lines, stdlib only, in the deploy job and `deploy/check_cell.py`.
- Bad, because it proves an IMG, not a good map: a tile the reader can't join only shows in the reader.
- Bad, because a rebuilt cell's tile always uploads anew (its hash changes each build).
