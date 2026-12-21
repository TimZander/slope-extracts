---
status: accepted
date: 2026-12-21
decision-makers: the owner
---
# Read the live site again, within bounds, when it is caught mid-deployment

## Context and Problem Statement

For some seconds after a deployment goes live, Cloudflare Pages can answer a file of the previous
deployment, even to a read that carries its own query string. During the BC rebuild (2026-12-20/21),
six runs failed for this reason, all within about 25 s of a deployment: five in the deploy job's check
once deployed, one in the plan job. Each read the manifest from one deployment and a tile index from the
other, and failed "is N bytes, not the M the manifest gives". Sometimes the tile index was the older
file, sometimes the manifest. Nothing bad was published and no cell was lost. But the runs went red, which
hid the real failures, and the failed plan wasted a run. The owner asked for a bounded wait-and-reread that
still fails when the site stays inconsistent (2026-12-21; change `live-read-reread`).

## Considered Options

- Leave it: red runs a few times a day, each fixed by the next run.
- Re-read only the mismatched tile index.
- Re-read the manifest and every tile index (the whole snapshot), only on a size mismatch, 20 s apart, at
  most 6 more times; in the check once deployed, also when the manifest read with the indexes isn't
  the deployed one.
- Re-read on any failure of the live checks.

## Decision Outcome

Chosen option: the whole snapshot, on a size mismatch only, with a 20 s wait and at most 6 more reads.
- Either file can be the stale one, so re-reading one index can't settle it.
- Re-reading on any failure would turn a malformed or tampered file into a two-minute wait, and would
  blur what the checks guard.
- The bounds: every mismatch seen came within about 25 s of a deployment, and a passing check took 52 s.
  20 s is already the check once deployed's interval between reads. About 2 minutes is twice the
  propagation seen, small next to a run and to the existing 10-minute bound, and a lasting mismatch still
  fails.
- In the check once deployed, the manifest read with the tile indexes must be the deployed bytes (run
  50804945257 got the older manifest again after the wait). Otherwise a consistent but older snapshot
  would pass the check while it checked the wrong deployment.

The owner accepted both open questions of `live-read-reread` on 2026-12-21, as recommended: the bounds
(20 s apart, at most 6 more reads) and leaving cell files out of the re-read.

### Consequences

- Good, because a deployment caught mid-propagation no longer turns a run red, and a plan read during it
  plans as usual.
- Good, because every check still runs on the snapshot that passed, and the hash tie uses that
  snapshot's bytes.
- Bad, because a run whose live site really is broken fails about 2 minutes later.
- Not covered: `hashes.json`, the hash tie and cell files are not re-read. No run failed there, and the
  deploy job's assembly reads a site its previous run deployed minutes earlier. If one fails there,
  that is a new change.
