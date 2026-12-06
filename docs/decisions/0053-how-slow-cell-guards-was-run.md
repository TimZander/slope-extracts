---
status: accepted
date: 2026-12-06
decision-makers: Claude; the owner's three choices are in ADRs 0050-0052
---
# How slow-cell-guards was run

## Context and Problem Statement

Learning mode: how the change was found, split, reviewed and checked.

## Decision Outcome

- **Finding the cause.** The job's log was empty, so the job (`157_-443`, `157_-442`, `157_-441`) was rebuilt
  here in one process, memory sampled every 30 s: 410 s, 1,329 s, then `157_-441` past 80 minutes, memory
  flat at 7 GB, so not a leak. A per-polygon timing of its 2 m tier 0 found the one 5.5-million-point polygon.
  Ring-by-ring simplify, simplify without topology and 2,048/1,024 px blocks were each timed (ADR 0049).
- **Split.** One change for the three parts (blocks, the limit, the retry list): the owner's three answers were
  given together, and the limit and the list only make sense with each other.
- **Spec review:** two rounds. Round 1: 2 blockers (a process per cell lost the catalogue's failure; a deploy
  changing only `retry.json` would fail the check after deploy) and 3 should-fixes, all fixed through the spec.
  Round 2: no blocker; 2 should-fixes (where the job state file lives; who removes a killed child's folder),
  fixed before apply.
- **Apply:** tests first, 53 failing before any code; a test's arithmetic was wrong twice and fixed in the test.
  Existing tests that patch `build` in-process pass `run_inline`, which resets module state as a new process.
- **Security review** (a fresh agent; the skill reads another repository's `origin/HEAD` in this session):
  nothing exploitable; three hardenings taken (exact `version`, ASCII digits, the read retried after a 5xx).
- **Conformance review:** conforms with gaps; one real gap fixed (an uncovered listed cell kept when nothing was
  built), and the scenarios' THENs asserted directly (the log lines, a real 2,304 m line, neighbouring cells, a
  5 km tier 1 region, a live site with no list). Each new test was seen to fail against the earlier code.
- **The real build here** (4 cores, 16 GB, the change's per-cell processes, `-u`): `157_-441` in 1,510 s
  (before: past 80 minutes), now split into quarters (its `t0-2m` is 25.3 MB, over the 20 MiB limit) with a
  14.36 MB tile; `157_-442` in 666 s (before: 1,329 s), tile 6.13 MB. Exit 0.

### Consequences

- Good, because the change was checked on the cells that broke the build, not only on test data.
