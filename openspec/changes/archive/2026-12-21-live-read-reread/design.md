# Design: read the live site again when it is caught mid-deployment

## Context

`publish.fetch_live` reads `manifest.json` and then every tile index it lists, each with a query string
of its own so the CDN cache never answers ("The pipeline reads the live site past its edge cache"). It
fails when a tile index's size isn't the manifest's `indexBytes` for it. The plan job, the deploy job's
assembly and the check once deployed (`verify_live`) all call it.

Pages serves a new deployment from several places, and for a short while after a deployment some answer
with the previous one. The query string gets past the cache, but not past that. Six runs of the BC rebuild
read the manifest from one deployment and a tile index from the other:

| Run | Step | Seconds after the deployment was created | Which file was older |
|---|---|---|---|
| 50784645052 | check once deployed | about 24 | the tile index |
| 50804945257 | check once deployed | about 23 | the manifest (the index was the newer, larger one) |
| 50808509769, 50810477684 | check once deployed | about 20–25 | the manifest |
| 50831083027 | check once deployed | about 23 | the tile index |
| 50764284849 | plan | about 12 after the previous run's deploy job ended | the tile index |

A check that passed in the same period took 52 s, most of it the wait for the manifest to go live.

## Goals / Non-Goals

**Goals:** stop failing a run on a size mismatch that a short wait clears; keep every check whole; fail
within a bounded time when the mismatch persists.

**Non-Goals:**
- Re-reading on any other failure: a malformed file, a 404, a cell in the wrong tile or wrong counts still
  fail at once.
- Re-reading cell files (`read_back`, and the one cell file per tile that the check once deployed reads).
  No run failed there. Open question 2.
- Re-reading `hashes.json` or a failure of the hash tie ("The live hashes belong to the live manifest").
  The deploy job's assembly reads the site its previous run deployed at least minutes earlier, after
  that run's own build, so it does not meet a deployment mid-propagation; no run failed there.
- Comparing the tile indexes with the deployed bytes in the check once deployed. A stale index of the
  same size still passes it, as before this change; D3 only makes the manifest the deployed one.
- Changing the schedule, the workflow file or anything the site serves.

## Decisions

### D1. What is read again: the whole snapshot

On a mismatch, the manifest and every tile index are read again, not just the one index. Either file
can be the stale one (run 50804945257 had the newer index), so only a fresh manifest with fresh indexes
gives a consistent view. The site has 90 tiles, about 4.5 MB of indexes in all, and a whole plan job
takes about 6 s, so a full re-read costs seconds.

### D2. The bounds: a 20 s wait, at most 6 more reads (assumption; open question 1)

The job waits 20 s between reads, then reads again, at most 6 more times. So a persistent mismatch
fails about 2 minutes later than today, plus the reads themselves. Why these numbers:
- the mismatches seen were all within about 25 s of a deployment, and a check that passed took 52 s;
- 20 s is already the check once deployed's interval between reads (`LIVE_READ_INTERVAL`);
- 2 minutes gives twice the minute that propagation appeared to take, and is small next to a run (10–60
  min) and to the 10-minute bound the check once deployed already has;
- a site that is truly inconsistent still fails, in about 2 minutes.

### D3. The check once deployed also requires the deployed manifest in its snapshot

`verify_live` first waits until `manifest.json`, `hashes.json` and `retry.json` are the bytes deployed,
then calls `fetch_live`. In run 50804945257 that second manifest read got the older manifest again. A
consistent but older snapshot would then pass the check while checking the wrong deployment. So in the
check once deployed, a snapshot whose manifest isn't the deployed bytes counts as a mismatch too: it is
read again under the same bounds, and fails as before after them. These re-reads come after the
existing wait of up to 10 minutes for the deployed files, so a deployment that goes live late still gets
all of them.

### D3a. Over-size and missing files fail at once

A tile index over 4 MiB fails at its read, as today, before any size is compared; it is never re-read.
A re-read that finds no manifest fails: the first read found one, so planning as if the site had none
would rebuild every cell.

### D4. Only standard library, no new configuration

The bounds are module constants beside `LIVE_READ_INTERVAL`, with a `sleep` the tests replace. There
is no workflow input and no environment variable (CLAUDE.md: the plan and deploy jobs stay standard library;
no workflow input).

## Risks / Trade-offs

- A run with a broken live site fails about 2 minutes later. That is acceptable: the run takes far
  longer than that.
- If Pages ever takes longer than 2 minutes, runs fail as today. The same fix then applies with a
  larger bound, through a change.

## Open Questions

1. **The bounds.** Assumption: a 20 s wait and at most 6 more reads, so about 2 minutes. The owner may
   prefer another bound. Recommendation: keep it, because it is twice the propagation seen.
2. **Cell files.** Assumption: out of scope. `read_back` and the one cell file per tile that the check
   once deployed reads are not re-read. No run failed there, and a cell file's path keeps its bytes
   until the cell is rebuilt. Recommendation: leave them until a run fails there.
