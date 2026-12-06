---
status: accepted
date: 2026-12-06
decision-makers: the owner (back of the queue); Claude (retry.json and its rules)
---
# Failed cells are listed in `retry.json` and built after every other cell

## Context and Problem Statement

The plan chooses cells in the areas' order, so a cell that fails every run is chosen first every run: with the
time limit (ADR 0051) it costs up to an hour of a job each time, ahead of new work.

## Considered Options

- Back of the queue: built after every other cell, still retried
- Skip after 3 failures until a recipe or code change
- Retry as before

## Decision Outcome

Chosen: **back of the queue** (owner, 2026-12-06). Rejected: skipping (a passing outage would leave cells
unbuilt until someone intervenes); as before (the slot loss this change ends).

Claude's: the list is a site file, `retry.json` (`slope-retry` version 1), not a manifest key, so the readers'
contract is untouched. The deploy job writes it from the live list: cells built now leave it, planned cells whose
job's artifact arrived without their folder join it (the missing folder says so; `failed.json` isn't trusted for
it), cells no area covers drop. A cell whose job left no artifact isn't added. Further choices, each with a
visible effect:

- a run that built nothing deploys when the list would change, else a cell failing alone is never listed;
- a broken list fails the plan and the deploy, as a broken manifest does; at most 1 MiB (every covered id fits
  in under 100 KB);
- with no live manifest (the first-deploy switch reads a placeholder as none) it isn't read;
- its entry in `hashes.json` isn't checked on read-back: it is rewritten, never kept;
- the check after deploy waits until `manifest.json`, `hashes.json` and `retry.json` are all the ones deployed,
  since a deploy changing only the list leaves the manifest as it was.

### Consequences

- Good, because one bad cell never delays new work, and it is still retried once the backlog is done.
- Bad, because a cell that failed for a passing reason waits behind every other cell.
