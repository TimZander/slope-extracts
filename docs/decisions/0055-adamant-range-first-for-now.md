---
status: accepted
date: 2026-12-20
decision-makers: the owner
---
# Build the Adamant Range's 15 cells first, through a temporary area

## Context and Problem Statement

The BC rebuild of ADR 0054 runs in the plan's order: areas in `areas.json`'s order, each area's cells by
row then column, at 48 cells a run and about 64 minutes a run. The 15 cells around the Adamant Range
(rows 205–207, columns −474 to −470) stood 360–484 places down the queue, about 8–11 runs away. The owner
wanted them live sooner.

## Considered Options

- Run the build by hand: it has no inputs (ADR 0007), so it only builds the next cells in plan order.
- A priority list in the plan: a change to the plan's requirements, with spec, review and archive. That
  is 2–3 hours of work for a gain of 3–7 hours.
- A temporary area first in `areas.json` whose box covers exactly those cells. The plan walks areas in
  list order and takes each cell once, at the first area that covers it.

## Decision Outcome

Chosen option: the temporary area, `adamant` ("Adamant Range", source `hrdem`, box 51.26–51.99° N,
118.49–117.26° W), because it is a data-only edit that the plan's existing rules turn into the ordering
wanted.

### Consequences

- Good, because the 15 cells lead the next run. A dry run against the live site showed exactly those 15
  first and the rest of the order unchanged (2,152 cells to build either way).
- Good, because nothing else about the cells changes. They are inside British Columbia, so they have the
  same source (`hrdem`), recipe (3), MRDEM-30 fill and attribution. The site's coverage is unchanged
  (4,322 cells).
- Bad, because the manifest lists one more area while it stands. The app shows area names only in its
  "covers … only" message, so this is harmless.
- Temporary: a follow-up PR removes the entry once the 15 cells are live. The cells stay, covered by
  British Columbia.
