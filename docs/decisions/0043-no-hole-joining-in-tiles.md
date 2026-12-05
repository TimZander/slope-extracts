---
status: accepted
date: 2026-12-05
decision-makers: the owner
---
# A tile writes one `Data` line per ring and lets mkgmap cut the holes

## Context and Problem Statement

The reader joins a polygon's holes into its outer ring before compiling, to save phone time. The build
job compiles on a runner, where time is cheap.

## Considered Options

- One `Data<tier>` line per ring, outer first; mkgmap cuts the holes
- Port the reader's hole joining

## Decision Outcome

Chosen option: "one line per ring" (owner, 2026-12-05): the Polish writer is new, simple code, and the
largest split cell still compiles in about a minute (ADR 0048).

### Consequences

- Good, because the writer is small and has nothing to get wrong about bridges.
- Bad, because the tile and the reader's own compile of the same cell are not the same map in detail.
