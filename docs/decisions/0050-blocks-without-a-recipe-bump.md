---
status: accepted
date: 2026-12-06
decision-makers: the owner
---
# Blocks apply to cells built from now on; no recipe bump

## Context and Problem Statement

Cutting tier 0 into blocks (ADR 0049) changes a cell's tier 0 bytes, not what it covers: the pieces of a
region meet along straight lines, in one class, drawn alike. `recipe.py` says any change to its numbers bumps
`RECIPE`, which rebuilds every published cell.

## Considered Options

- Leave published cells as they are; only cells built from now on are cut
- Bump the recipe and rebuild every cell

## Decision Outcome

Chosen: **leave them** (owner, 2026-12-06), after asking how many files it adds (none: the same files per
cell, about 2 % more polygons inside). Rejected: a rebuild of every published cell, days of runs for no change
a reader sees. `BLOCK_M` is the one number in `recipe.py` whose change needs no bump, and says so.

### Consequences

- Good, because no mass rebuild.
- Bad, because two cells of one recipe may differ in how their tier 0 is cut.
