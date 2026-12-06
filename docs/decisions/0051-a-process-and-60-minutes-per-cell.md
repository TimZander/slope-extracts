---
status: accepted
date: 2026-12-06
decision-makers: the owner (the limit, 60 minutes); Claude (a process per cell, the job state file, -u)
---
# Each cell is built in a process of its own, ended after 60 minutes; the log is unbuffered

## Context and Problem Statement

A cell that runs too long held its job to the job's 5-hour limit, and its two neighbours with it. The job's log
showed nothing: Python buffers its output when it isn't a terminal, so every line was lost when the job was
killed.

## Considered Options

- A time limit per cell: 60 minutes, or 30
- No limit, only the faster polygons

## Decision Outcome

Chosen: **60 minutes per cell** (owner, 2026-12-06), about 2.7 times the slowest healthy cell seen (22 minutes);
three cells at the limit stay within the job's 300 minutes. Rejected: 30 minutes (could fail slow but healthy
cells on a slower runner); no limit (the next pathological cell would hold a job again).

Claude's, to make the limit enforceable: each cell runs as `python -u -m slope_extracts.build_cell --one`, in a
new session; past the limit the parent kills the session's process group, so a running mkgmap goes too, and it
removes the cell's folder after any failed child, a signal included. What a job's cells share, a catalogue that
went unanswered (ADR 0039), moves to a job state file outside the artifact, written whole and renamed; one that
can't be read records nothing. The projects probe now runs once per `hrdem` cell rather than once per job: one
small request per cell, accepted. The build step runs Python with `-u`.

### Consequences

- Good, because no cell can hold a job past an hour, and the log shows where a cell was when it stopped.
- Bad, because each cell pays Python's start-up (about a second) and one extra probe request per `hrdem` cell.
