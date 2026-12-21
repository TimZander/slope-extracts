# Proposal: read the live site again when it is caught mid-deployment

## Why

During the BC rebuild (2026-12-20/21), five runs failed at the deploy job's "Check the live site" step and
one at the plan job. Each failure was "the live manifest is not valid: tiles/<t>/index.json is N bytes, not
the M the manifest gives". Every one came within about 25 seconds of a deployment going live, when Cloudflare Pages
served one file a version behind the other. Sometimes the tile index was the older one, sometimes the
manifest. Each deployment was good: the next run read a consistent site, and no cell was lost. But the
red runs hid the real failures (NRCan timeouts), and a failed plan wasted a run. The owner asked for a
bounded wait-and-reread that still fails when the site stays inconsistent (2026-12-21).

## What Changes

- When the plan or deploy job reads a tile index whose size isn't the one the manifest gives it, it
  waits a short time and reads the manifest and every tile index again, a bounded number of times,
  and fails as before when they still disagree. Every other check of the live manifest fails at once.
- The deploy job's check once deployed also reads them again when the manifest it reads alongside the
  tile indexes is not the one just deployed, under the same bounds.
- The bytes kept for the hash tie are those of the read that passed.
- The edge-cache requirement no longer claims a read past the cache always gets the live deployment's
  file. The live-manifest requirement is reworded to fit 500 characters (`overview` "is unused", same
  meaning).
- No change to the site's files, the cell format, the manifest, or the workflow file.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `slope-extract`: the live manifest check gains a bounded re-read on a manifest/tile-index size
  mismatch; the check once deployed re-reads when the manifest it reads is not the one deployed.

## Impact

- `slope_extracts/publish.py` (`fetch_live`, `verify_live`): standard library only, as the plan and
  deploy jobs require.
- Tests in `tests/`, with a fake site that answers stale files for the first reads.
- An ADR for the bounds.
