## ADDED Requirements

### Requirement: Tier 0 polygons are made block by block

Tier 0's polygons (its bands at 3 m and at 2 m, and its cliffs) SHALL be made from the class raster,
classified and sieved over the whole buffered cell, separately in each square block of 2,304 m whose edges
lie at multiples of 2,304 m on the cell's UTM grid: a region reaching several blocks becomes one polygon per
block, each simplified and filtered by area on its own. Tiers 1–4 SHALL be made whole.

#### Scenario: A region across a block line

- **WHEN** a tier 0 region of one class reaches across the line at easting 460,800 m
- **THEN** the layer holds a polygon on each side of it, and no polygon reaches more than 5 m across the line

#### Scenario: Neighbouring cells cut alike

- **WHEN** a tier 0 region within 1 km of the shared edge of two cells in one UTM zone crosses that edge and a block line
- **THEN** both cells cut it along the same block line, and each keeps its own side of the cell edge

#### Scenario: Tiers 1–4 stay whole

- **WHEN** a tier 1 region of one class spans 5 km
- **THEN** `t1-4` holds it as one polygon

### Requirement: A cell's build ends after 60 minutes

Each cell SHALL be built in a process of its own. A cell still building 60 minutes after it started
SHALL be ended with every process it started, mkgmap included, and SHALL fail, keeping its previous
files; the job SHALL go on to its next cell. A catalogue's failure SHALL carry over to the job's later cells,
as "A build job stops asking a catalogue that failed it" says.

#### Scenario: A cell that runs too long

- **WHEN** the first of a job's three cells is still building after 60 minutes
- **THEN** it is ended, the job's artifact holds no folder for it, the other two cells are built, and the job ends red

#### Scenario: A cell ended while it compiles its tile

- **WHEN** a cell reaches 60 minutes while its mkgmap run is going
- **THEN** that mkgmap run is ended too, before the next cell starts

#### Scenario: The catalogue fails in one cell's process

- **WHEN** a job's first `hrdem` cell fails because every catalogue request went unanswered
- **THEN** its second `hrdem` cell's process fails without sending a catalogue request

#### Scenario: A cell's process fails

- **WHEN** a cell's process exits with an error, or is killed by signal 9 after writing a layer
- **THEN** the cell fails, the job's artifact holds no folder for it, its previous files are kept, and the job builds its next cell

### Requirement: The build log shows each line as it is printed

The build step SHALL run Python with its output unbuffered, so each line a cell's build prints reaches the
job's log when printed, not when the job ends.

#### Scenario: Reading the build step

- **WHEN** the workflow file is read
- **THEN** the step that builds the cells runs Python with `-u`

#### Scenario: A cell ended at its limit

- **WHEN** a cell is ended at 60 minutes after printing its lidar and mosaic lines
- **THEN** the job's log holds those lines, and the line saying the cell was ended

### Requirement: The site lists the cells that failed

Each deploy SHALL write `retry.json`: JSON with exactly `format` `slope-retry`, `version` 1 and `cells`,
covered cell ids each once in row then column order: the live list's cells this run didn't build, and
the run's planned cells whose job artifact holds its `jobs.txt` but no folder for them. A cell no area
covers SHALL be left off.

#### Scenario: A cell fails

- **WHEN** the live `retry.json` lists no cell, and a run's job builds two of its three cells
- **THEN** the deployed `retry.json` lists the third

#### Scenario: A listed cell builds

- **WHEN** the live `retry.json` lists a cell, and a run builds it
- **THEN** the deployed `retry.json` doesn't list it

#### Scenario: A job leaves no artifact

- **WHEN** a build job is cancelled before uploading its artifact
- **THEN** its cells are not added to `retry.json`, and those it already listed stay

### Requirement: The retry list read back is checked

The plan and deploy jobs SHALL read the live `retry.json`, at most 1 MiB, unless they read no live
manifest; one answering 404 SHALL list no cell. Either job SHALL fail when it answers otherwise, is over
1 MiB, isn't of its form, or lists an id not of the form `<row>_<col>`, one twice, or out of row then
column order. Listed cells no area covers SHALL be ignored; `/retry.json`'s entry in `hashes.json` SHALL be
unchecked.

#### Scenario: The first run after this change

- **WHEN** the live site has no `retry.json`
- **THEN** the plan chooses cells as before, and the deploy writes a `retry.json`

#### Scenario: No live manifest

- **WHEN** the first-deploy switch reads a placeholder site's manifest as none
- **THEN** neither job requests `retry.json`, and the deploy writes one listing the run's failed cells

#### Scenario: A list not of its form

- **WHEN** the live `retry.json` lists `"../x"`
- **THEN** the plan job fails, and no cell is built

### Requirement: The plan builds failed cells last

The plan job SHALL order the cells it chooses by the areas' list order and each area's coverage order,
those the live `retry.json` lists after all others, and keep the first 48. A listed cell SHALL still be
chosen when the rules for choosing a cell hold for it.

#### Scenario: A failed cell behind new work

- **WHEN** 60 cells are to be built, the first of them in the areas' order listed in `retry.json`
- **THEN** the run builds the 48 first unlisted cells, and not the listed one

#### Scenario: A failed cell with nothing ahead

- **WHEN** the one cell to be built is listed in `retry.json`
- **THEN** the run builds it

## MODIFIED Requirements

### Requirement: Deploying adds to the live site

The deploy job SHALL create a deployment of Pages project `slope-extracts` on branch `main` from a
manifest naming every file of the site: every built cell's files, each tile's index and overview, the
new manifest, `hashes.json`, `retry.json`, `404.html` and `LICENSE.txt`, with `_headers` beside it. A run that built no
cell SHALL deploy nothing, unless the live manifest is version 1 or `retry.json` would change.

#### Scenario: A second run

- **WHEN** a run builds one more cell
- **THEN** the deployed site holds both cells' files, tile indexes listing both and a manifest counting both

#### Scenario: Nothing built

- **WHEN** the live manifest is version 2, every cell of a run failed, and the live `retry.json` already lists each
- **THEN** nothing is deployed, and the live site stays as it was

#### Scenario: A cell fails alone

- **WHEN** the live manifest is version 2, a run's one planned cell fails, and the live `retry.json` doesn't list it
- **THEN** the run deploys a site whose files are the live ones but `hashes.json` and `retry.json`, which lists the cell

### Requirement: The site sets its CORS and cache headers

`_headers` SHALL send `Access-Control-Allow-Origin: *` and `X-Content-Type-Options: nosniff` on every path,
and one `Cache-Control` per path:
one day for cell files (`/cells/…`, quarters' included), an hour for `LICENSE.txt` and tile overviews,
five minutes for `manifest.json`, `hashes.json`, `retry.json` and tile indexes.
A missing path SHALL answer from `404.html`.

#### Scenario: Reading the headers file

- **WHEN** `_headers` is read
- **THEN** no path matches two rules that set `Cache-Control`

#### Scenario: The overview's cache

- **WHEN** `_headers` is read
- **THEN** `/tiles/19_-54/overview.json.gz` matches one rule, which caches it for an hour, and
  `/cells/158_-425/t1-4.json.gz` matches one, which caches it for a day

#### Scenario: A quarter's cache

- **WHEN** `_headers` is read
- **THEN** `/cells/158_-425/316_-850/t0-2m.json.gz` matches one rule, which caches it for a day

#### Scenario: The hashes' cache

- **WHEN** `_headers` is read
- **THEN** `/hashes.json` matches one rule, which caches it for five minutes

#### Scenario: The retry list's cache

- **WHEN** `_headers` is read
- **THEN** `/retry.json` matches one rule, which caches it for five minutes

#### Scenario: A tile index's cache

- **WHEN** `_headers` is read
- **THEN** `/tiles/19_-54/index.json` matches one rule, which caches it for five minutes

### Requirement: The site lists its files' hashes

Each deploy SHALL write `hashes.json`: JSON with exactly `format` `slope-hashes`, `version` 1, and
`files` mapping every file of the deployment but itself and `_headers`, as `/<path>`, to its Pages
hash: the first 32 lowercase hex digits of the BLAKE3 hash of the file's base64 text followed by its
extension, the text after its name's last dot.

#### Scenario: A file's hash

- **WHEN** the site holds `a.json` with the two bytes `{}`
- **THEN** `hashes.json` maps `/a.json` to `ec47da64e7da6749028b38bc647d8a22`

#### Scenario: A cell file's hash

- **WHEN** the site holds `a.json.gz` with the two bytes `{}`
- **THEN** `hashes.json` maps `/a.json.gz` to `c4d46c65815aef2535f97005ed44d325`, hashed with extension `gz`

#### Scenario: A deployed site

- **WHEN** a run deploys a site of one cell, of one area whose coverage lies in one tile
- **THEN** `hashes.json` lists that cell's files under `cells/`, its tile's index and overview,
  `manifest.json`, `retry.json`, `404.html` and `LICENSE.txt`, each with its hash, and nothing else

### Requirement: A deploy reads back only what it needs

The deploy job SHALL read back from the live site `hashes.json`, `retry.json`, the kept cells' `t1-4` files (for the
tile overviews) and each kept file `hashes.json` doesn't list, and deploy the kept files from the bytes read; it SHALL
take every other kept file's hash from `hashes.json` unread. With no live manifest it SHALL read no
`hashes.json`; one answering 404 SHALL list nothing. A kept cell is one the new manifest lists and
this run didn't build.

#### Scenario: A run after a run

- **WHEN** the live site holds one cell and its `hashes.json`, Cloudflare holds every kept hash, and a run builds another cell
- **THEN** the deploy job requests from the live site `manifest.json`, every tile index it lists,
  `hashes.json`, `retry.json` and the first cell's `t1-4` file only, and the deployment names both cells' files

#### Scenario: The first run after this change

- **WHEN** the live site holds one cell and no `hashes.json`, and a run builds another cell
- **THEN** the deploy job reads back and checks all three of the first cell's files, as before, and
  the new `hashes.json` lists both cells' files

#### Scenario: A hash not of its form

- **WHEN** the live `hashes.json` maps a kept file to `"zz"`
- **THEN** the deploy job fails and nothing is deployed

### Requirement: The pipeline reads the live site past its edge cache

Every read of the live site by the plan and deploy jobs (manifest, `hashes.json`, `retry.json`, tile indexes,
read-back files and the check once deployed) SHALL carry a query string of its own, so the CDN's cache never
answers it and each read gets the files of the live deployment.

#### Scenario: A file the CDN still caches

- **WHEN** the CDN still holds a file of the previous deployment and the plan job reads that path
- **THEN** the request carries a query string, and the plan reads the live deployment's file

### Requirement: A run builds missing and stale cells, at most 48

The plan job SHALL read the live manifest and tile indexes and choose each covered cell once that its tile's
`cells` and `quartered` don't list, lists with another recipe number, lists as built more than 300 days ago,
or lists whole with `t0-2m` left out (not empty), or lists without its compiled tile: at most 48, in the
order "The plan builds failed cells last" gives, in jobs of 3 cells. With none to build, no build job SHALL
run, nor a deploy job unless the live manifest is version 1.

#### Scenario: A stale cell

- **WHEN** a cell was built with recipe 0 and the current recipe is 1
- **THEN** the next run builds it again

#### Scenario: The yearly refresh

- **WHEN** a cell was built 2025-11-01 and the plan runs on 2026-11-23
- **THEN** the run builds it again; on 2026-06-01 it would not have

#### Scenario: Nothing left

- **WHEN** the live manifest is version 2 and every cell of every area is built with the current recipe
  and has its compiled tile of the current compiled-tile version, or needs none
- **THEN** the run ends after the plan job

#### Scenario: A whole cell built without its 2 m layer

- **WHEN** its tile index lists a cell in `cells`, built today with the current recipe, with its `t0-2m` left out
- **THEN** the run builds it again

#### Scenario: A split cell with a quarter's 2 m layer left out

- **WHEN** its tile index lists a cell in `quartered`, built today with the current recipe, with one quarter's `t0-2m` left out
- **THEN** the run doesn't build it

#### Scenario: A flat cell

- **WHEN** its tile index lists a cell built today with the current recipe, every layer empty, with no `tile`
- **THEN** the run doesn't build it

#### Scenario: The first run on the grid

- **WHEN** the live manifest is version 1
- **THEN** the plan reads its built cells as built, and builds none of them again for the move onto the grid;
  those with polygons in `t0-3m` or `t1-4` are built again for their tiles

### Requirement: The deploy job checks the live site once deployed

Once the deployment is created, the deploy job SHALL read the live site, with no credential, until its
`manifest.json`, `hashes.json` and `retry.json` are the bytes it deployed, for at most 10 minutes. It SHALL
then check that manifest and every tile index it lists as the plan job does, and, in each tile, one file of
its first built cell that has one against that file's entry and the cell-file checks. The job SHALL fail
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

- **WHEN** the live manifest is the one deployed but a tile index or the checked cell file is not the one its entry gives
- **THEN** the deploy job fails, naming that file

#### Scenario: The check holds no secret

- **WHEN** the workflow is read
- **THEN** the step that checks the live site has no secret in its environment and runs only after the deployment is created
