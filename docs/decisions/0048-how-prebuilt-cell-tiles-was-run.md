---
status: accepted
date: 2026-12-05
decision-makers: Claude (recorded for learning mode)
---
# How prebuilt-cell-tiles was run

## Context and Problem Statement

This repository records how a change was run (learning mode). This change was relayed between two
sessions, reviewed three times before code, and benched on the largest live cell.

## Considered Options

- Record the run in an ADR
- Leave it to the PR body

## Decision Outcome

Chosen option: "an ADR", as learning mode asks.

- **Spike first (2026-12-05):** live cells compiled with mkgmap r4923: 2.4–8.9 MB, 2.5–8.7 s, about 1 GB.
  The owner then made four decisions (ADRs 0041–0044).
- **Relayed:** the earlier session's notes went to the new one through a handoff note kept in the
  reader's private repository, so nothing private reached this public one.
- **Three spec review rounds**, the third the last the workflow allows: round 1 found two blockers (the
  new rebuild rule left the plan requirement's scenarios contradicting it; the entry's "exactly" against
  an optional `tile`) and put five choices to the owner (ADRs 0045–0047); round 2 found two wording
  blockers and one more owner choice (a rejected compile); round 3 one wording blocker. The owner chose
  to apply without a fourth round.
- **Tests first:** 438 Python tests (new: `tests/test_tile.py`, `tests/test_tile_site.py`) and the Node
  suite, seen to fail before the code.
- **Bench of the largest split cell** (`181_-467`, 17.9 MB of gzip `t0-3m` + `t1-4`), compiled locally
  with the vendored jars on Java 21: a 16.3 MB tile in 64.5 s, peak 1.67 GB. It fits the 20 MiB limit,
  `-Xmx6g` and the 10-minute cap; a runner may be slower.

### Consequences

- Good, because each owner choice was made at its real size (the cell counts came from the live site).
- Bad, because three review rounds cost time on wording an earlier, closer self-review would have caught.
