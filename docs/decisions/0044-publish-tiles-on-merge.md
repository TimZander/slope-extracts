---
status: accepted
date: 2026-12-05
decision-makers: the owner
---
# Tiles are published as soon as the change merges; their use waits for the reader's watch test

## Context and Problem Statement

Tiles cost runs and site files whether or not a reader uses them. The reader's change to download and
join them waits for its own watch test of a map joined from many tiles.

## Considered Options

- Publish on merge, so the reader can test against the live site
- Hold publishing behind a switch until the reader is ready

## Decision Outcome

Chosen option: "publish on merge" (owner, 2026-12-05). A reader that doesn't know `tile` ignores it on a
cell's entry, so publishing early breaks nothing.

### Consequences

- Good, because the reader's change is tested against real tiles.
- Bad, because the backfill (about 49 runs, ADR 0046) runs before anything uses it.
