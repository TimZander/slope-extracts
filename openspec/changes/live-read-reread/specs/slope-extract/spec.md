## ADDED Requirements

### Requirement: A live site caught mid-deployment is read again

When the plan or deploy job reads a tile index whose size isn't the one the manifest gives it, it SHALL
wait 20 seconds and read the manifest and every tile index again, at most 6 more times, and fail as
before if the last read still disagrees. No other failure of the live manifest's checks SHALL be read
again. The bytes kept for the hash tie SHALL be those of the read that passed.

#### Scenario: A tile index a version behind

- **WHEN** the live manifest gives a tile index 900 bytes, the first read of that index answers the earlier 850-byte one, and the next read answers the 900-byte one
- **THEN** the plan job waits 20 seconds, reads the manifest and every tile index again, and plans from the second read

#### Scenario: A manifest a version behind

- **WHEN** the first read of the manifest answers the earlier one, whose size for a tile index is less than the index the site answers, and the next read answers the current manifest
- **THEN** the plan job reads both again and plans from the current manifest and its indexes

#### Scenario: A mismatch that lasts

- **WHEN** a tile index is never the size the manifest gives it
- **THEN** the plan job reads 7 times in all, 20 seconds apart, then fails with "the live manifest is not valid" naming that index, and nothing is built

#### Scenario: Another failure is not read again

- **WHEN** a tile index lists a cell outside its tile
- **THEN** the plan job fails at the first read, without waiting, and nothing is built

#### Scenario: The hash tie uses the read that passed

- **WHEN** the deploy job's first read finds a tile index a version behind, and its second read passes
- **THEN** the bytes it ties to `hashes.json` are the second read's manifest and tile indexes

### Requirement: The check once deployed reads again a manifest that isn't the one deployed

In the deploy job's check once deployed, a manifest read with the tile indexes that isn't the bytes the
job deployed SHALL count as a mismatch of "A live site caught mid-deployment is read again": read again
under the same bounds, and a failure after them.

#### Scenario: The earlier manifest again

- **WHEN** the live manifest has been the deployed one, then the read made with the tile indexes answers the earlier manifest once, then the deployed one
- **THEN** the check waits 20 seconds, reads the manifest and every tile index again, and checks the deployed ones

#### Scenario: The earlier manifest that lasts

- **WHEN** the read made with the tile indexes answers the earlier manifest every time, though it is consistent with its own tile indexes
- **THEN** the deploy job fails after 6 more reads, naming `manifest.json`, rather than checking the earlier deployment

## MODIFIED Requirements

### Requirement: The live manifest is checked, with its tile indexes

The plan and deploy jobs SHALL read `manifest.json` and each tile index it lists (each at most 4 MiB),
and fail when any isn't of its form, a listed tile index answers other than 200 or isn't the size the
manifest gives it (after its re-reads), a tile index lists a cell outside its tile or a built cell outside
its coverage, or its counts or masks differ from the manifest's. A tile's `overview` is unused. The deploy job SHALL fail when it reads another manifest
version than the plan job did.

#### Scenario: A tile index missing

- **WHEN** `manifest.json` lists tile `19_-54` and `tiles/19_-54/index.json` answers 404
- **THEN** the plan job fails and nothing is built

#### Scenario: A cell in the wrong tile

- **WHEN** `tiles/19_-54/index.json` lists cell `150_-431`
- **THEN** the plan job fails with "the live manifest is not valid"

#### Scenario: The plan and deploy read different versions

- **WHEN** the plan job read a version 1 manifest, and the deploy job reads a version 2 one
- **THEN** the deploy job fails and nothing is deployed

### Requirement: The deploy job checks the live site once deployed

Once the deployment is created, the deploy job SHALL read the live site, with no credential, until its
`manifest.json`, `hashes.json` and `retry.json` are the bytes it deployed, for at most 10 minutes. It SHALL
then check that manifest and every tile index it lists as the plan job does, and, in each tile, one file
of its first built cell that has one against that file's entry and the cell-file checks. The job SHALL fail
otherwise, naming what failed.

#### Scenario: A deployment that went live

- **WHEN** the live site answers with the manifest, `hashes.json`, tile indexes and files just deployed
- **THEN** the check passes, having read one cell file per tile with a built cell

#### Scenario: A deployment slow to go live

- **WHEN** the live manifest is the earlier one at first, then the one just deployed
- **THEN** the check reads it again until it is, and passes

#### Scenario: A deployment that changes only the retry list

- **WHEN** the deployment changes `retry.json` and `hashes.json` only, and the live site serves the earlier ones at first
- **THEN** the check reads them again until they are the ones deployed, and passes

#### Scenario: A deployment that never goes live

- **WHEN** the live manifest is still the earlier one after 10 minutes
- **THEN** the deploy job fails

#### Scenario: A broken live file

- **WHEN** the live manifest is the one deployed but a tile index is not the size its entry gives after 6 more reads, or the checked cell file is not the one its entry gives
- **THEN** the deploy job fails, naming that file

#### Scenario: The check holds no secret

- **WHEN** the workflow is read
- **THEN** the step that checks the live site has no secret in its environment and runs only after the deployment is created
