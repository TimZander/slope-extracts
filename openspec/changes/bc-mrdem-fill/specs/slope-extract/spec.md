## ADDED Requirements

### Requirement: Elevation in an hrdem area comes from NRCan lidar, then MRDEM-30

A cell of an `hrdem` area SHALL read the HRDEM 1 m mosaic's DTM tiles that NRCan's STAC catalogue
lists for its buffered frame, as a 2 m mosaic. Pixels no lidar covers SHALL take NRCan's MRDEM-30 DTM,
cubic-resampled; a pixel neither covers SHALL have none. Only URLs
`https://canelevation-dem.s3.ca-central-1.amazonaws.com/hrdem-mosaic-1m/<i>_<j>-mosaic-1m-dtm.tif`
and `https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-dtm.tif` SHALL be read.

#### Scenario: A cell partly covered by lidar

- **WHEN** lidar of project `BC-Example_2019-1m` covers 30% of an `hrdem` cell's frame and MRDEM-30
  covers all of it
- **THEN** its entry's `sources` are `lidar` 0.3, `dem10m` 0, `dem30m` 0.7 and `none` 0, its `projects`
  are `["BC-Example_2019-1m"]`, and slopes in both parts give polygons

#### Scenario: Lidar wins where both cover

- **WHEN** a pixel is covered by lidar at 1,200 m and by MRDEM-30 at 1,190 m
- **THEN** the cell's DEM holds 1,200 m there

#### Scenario: An untrusted URL in the catalogue's answer

- **WHEN** the catalogue lists a mosaic tile whose DTM is on another host, or is its `-dsm.tif`
- **THEN** that tile is not read

### Requirement: An hrdem cell fails when MRDEM-30 can't be read

An `hrdem` cell whose MRDEM-30 read fails SHALL fail, keeping its previous files, rather than be built
with its gaps empty. Each request for MRDEM-30 SHALL time out after 60 s, retried as other reads are.

#### Scenario: MRDEM-30 doesn't answer

- **WHEN** the MRDEM-30 file answers 404 or times out while an `hrdem` cell is built
- **THEN** the cell fails, keeps its previous files, and is planned again by the next run

### Requirement: An hrdem entry records its MRDEM-30 share and its projects

An `hrdem` cell's entry SHALL record `dem10m` 0, `dem30m` the share of its frame MRDEM-30 fills, and,
as `projects`, the lidar projects of every page of the catalogue's answer that meet the frame and have a
valid id.

#### Scenario: A project id that isn't a plain name

- **WHEN** the catalogue lists a project whose id holds `/` or a space
- **THEN** it is not recorded, and doesn't count as a project meeting the frame

#### Scenario: A 3dep cell's sources

- **WHEN** a `3dep` cell is built
- **THEN** its entry's `sources` are exactly `lidar`, `dem10m` and `none`, with no `dem30m`

### Requirement: An hrdem cell with no lidar project is built from MRDEM-30 alone

When the catalogue lists mosaic tiles but no lidar project meeting an `hrdem` cell's buffered frame,
the cell SHALL read no mosaic tile and SHALL be built from MRDEM-30 alone: its entry's `sources` SHALL be
`lidar` 0, `dem10m` 0, `dem30m` the share MRDEM-30 covers and `none` the rest, and its `projects` empty.

#### Scenario: A cell in the Selkirks with no lidar

- **WHEN** the catalogue lists a mosaic tile but no lidar project meeting an `hrdem` cell's frame, and
  MRDEM-30 covers all of it with slopes of 40°
- **THEN** no mosaic GeoTIFF is read, its entry's `sources` are `lidar` 0, `dem10m` 0, `dem30m` 1 and
  `none` 0, and its `t0-3m` and `t1-4` hold polygons

#### Scenario: A cell MRDEM-30 doesn't cover

- **WHEN** an `hrdem` cell has no lidar project and MRDEM-30 has no value anywhere in its frame
- **THEN** its entry's `sources` are `lidar` 0, `dem10m` 0, `dem30m` 0 and `none` 1, and every layer is
  empty, so it has no file

### Requirement: An hrdem cell with no lidar leaves out its 2 m layer

An `hrdem` cell whose frame has no lidar pixel SHALL leave out its `t0-2m` layer, whole or in each
quarter, with the left-out marker, no file and no warning, wherever its `t0-3m` holds a polygon, and
count the cell as built; where its `t0-3m` holds none, its `t0-2m` SHALL be empty. A `3dep` cell SHALL
keep its `t0-2m` whatever its lidar share.

#### Scenario: A cell built from MRDEM-30 alone

- **WHEN** an `hrdem` cell with no lidar is built whole
- **THEN** its entry's `t0-2m` is `{"bytes": 0, "tiers": {"0": {"polygons": 0, "points": 0}}}`, its folder
  holds no `t0-2m.json.gz`, and its `t0-3m` holds tier 0's bands and cliffs

#### Scenario: A cell with some lidar

- **WHEN** lidar covers 1% of an `hrdem` cell's frame
- **THEN** its `t0-2m` is built as usual, MRDEM-30's part included

#### Scenario: A cell of sea

- **WHEN** an `hrdem` cell with no lidar has no polygon in any layer
- **THEN** its `t0-2m` is `{"bytes": 0, "tiers": {}}` like its other layers, not the left-out marker

#### Scenario: A 3dep cell with no lidar

- **WHEN** a `3dep` cell's frame is all 10 m DEM
- **THEN** its `t0-2m` is built as usual

### Requirement: Each elevation source has its current recipe

A source's current recipe SHALL be the greater of the shared recipe and the source's own, if it has
one. A cell's entry SHALL name its area's source's current recipe, and the plan SHALL compare a built
cell's recipe with that only, so changing one source's own recipe rebuilds only that source's cells.

#### Scenario: Only one source's recipe moves

- **WHEN** the current recipe is 3 for `hrdem` and 2 for `3dep`, and a Colorado cell and a BC cell were
  both built today with recipe 2
- **THEN** the run builds the BC cell again and not the Colorado cell

#### Scenario: A later shared bump

- **WHEN** the shared recipe becomes 4 while `hrdem`'s own is 3, and a BC cell was built today with recipe 3
- **THEN** the run builds it again, and its entry names recipe 4

#### Scenario: A rebuilt BC cell

- **WHEN** an `hrdem` cell is built while the current recipe is 3 for `hrdem` and 2 for `3dep`
- **THEN** its entry names recipe 3

### Requirement: The catalogue must answer before a cell is built without lidar

An `hrdem` cell's build SHALL fail, keeping its previous files, when the catalogue lists no mosaic tile
with a trusted DTM URL for its frame (the mosaic covers all of Canada, so an empty answer is a failure),
when a catalogue request fails or answers in over 20 pages or 8 MiB, or, before it is built without
lidar, when the projects search over a place known to have lidar (Vancouver) finds none.

#### Scenario: An empty answer

- **WHEN** the catalogue answers with no mosaic tile for an `hrdem` cell's frame
- **THEN** the cell fails, keeps its previous files, and is planned again by the next run

#### Scenario: The projects search answers empty everywhere

- **WHEN** the catalogue lists mosaic tiles, but its projects search finds none for a cell's frame and
  none over Vancouver
- **THEN** the cell fails and keeps its previous files, rather than being built from MRDEM-30 alone

### Requirement: An entry's sources are lidar, dem10m and none, and dem30m on an hrdem cell

An entry's `sources` SHALL map exactly `lidar`, `dem10m` and `none`, or exactly those and `dem30m`, each
to a fraction from 0 to 1 of the cell's buffered frame. A `3dep` cell's SHALL have no `dem30m`; an
`hrdem` cell built from now on SHALL have it. The deploy job and the live tile-index check SHALL accept
either form, whatever the cell's source, and keep it as given.

#### Scenario: Sources with and without dem30m

- **WHEN** one entry's `sources` are `lidar`, `dem10m` and `none`, and another's are `lidar`, `dem10m`,
  `dem30m` and `none`
- **THEN** the deploy job and the live tile-index check accept both, and the tile index keeps each as given

#### Scenario: Sources with another key

- **WHEN** a build job's entry's `sources` hold `dem5m`, or lack `dem10m`
- **THEN** the deploy job fails and nothing is deployed

## MODIFIED Requirements

### Requirement: Tier 0 holds every band and the cliffs

Tier 0 SHALL hold bands `27`, `30`, `32`, `35` (35–45°), `45`, `50` (50°+) and cliffs `60`, which lie over
`50` from 60°. Cliffs
SHALL always come from the 2 m DEM (sieve 6 px, simplify 1.8 m, minimum 8 m²). Bands SHALL come from the
3 m DEM in layer `t0-3m` (sieve 10 px, simplify 2.7 m, minimum 18 m²) and, unless that layer is left
out, from the 2 m DEM in layer `t0-2m` (sieve 10 px, simplify 1.8 m, minimum 8 m²).

#### Scenario: A cone of known slopes

- **WHEN** a cell of a `3dep` area is built from a DEM of concentric rings at 28°, 31°, 33°, 37°, 42°, 47°, 53° and 62°
- **THEN** both tier-0 layers hold polygons in all seven classes, and its entry names recipe 2

#### Scenario: A plane at 62 degrees

- **WHEN** a DEM is a plane sloping 62°
- **THEN** its pixels are in band `50` and in cliffs `60` at tier 0

### Requirement: A run builds missing and stale cells, at most 48

The plan job SHALL read the live manifest and tile indexes and choose each covered cell once that its tile
doesn't list, lists with a recipe other than its source's, built over 300 days ago, whole with `t0-2m` left
out (not empty; except an `hrdem` cell with `lidar` 0), or without its compiled tile: at most 48, in the order "The plan builds
failed cells last" gives, in jobs of 3 cells. With none to build, no build job SHALL run, nor a deploy job
unless the live manifest is version 1.

#### Scenario: A stale cell

- **WHEN** a cell was built with recipe 0 and the current recipe of its source is 1
- **THEN** the next run builds it again

#### Scenario: The yearly refresh

- **WHEN** a cell was built 2025-11-01 and the plan runs on 2026-11-23
- **THEN** the run builds it again; on 2026-06-01 it would not have

#### Scenario: Nothing left

- **WHEN** the live manifest is version 2 and every cell of every area is built with its source's current
  recipe and has its compiled tile of the current compiled-tile version, or needs none
- **THEN** the run ends after the plan job

#### Scenario: A whole cell built without its 2 m layer

- **WHEN** its tile index lists a cell in `cells`, built today with the current recipe, with its `t0-2m` left out
- **THEN** the run builds it again, unless it is an `hrdem` cell whose `sources` give `lidar` 0

#### Scenario: A BC cell with no lidar built without its 2 m layer

- **WHEN** its tile index lists an `hrdem` cell in `cells`, built today with the current recipe, with its
  `t0-2m` left out and `sources` giving `lidar` 0
- **THEN** the run doesn't build it

#### Scenario: A 3dep cell with no lidar built without its 2 m layer

- **WHEN** its tile index lists a `3dep` cell in `cells`, built today with the current recipe, with its
  `t0-2m` left out and `sources` giving `lidar` 0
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

### Requirement: A built cell's entry gives its build and its layers

A whole cell's entry in a tile index SHALL hold exactly `recipe`, `built` (YYYY-MM-DD), `sources` (its
sources' fractions), `projects` (the lidar projects meeting its frame, ids of 1 to 100 letters, digits, `_` and `-`), `layers`: for each of
`t0-3m`, `t0-2m` and `t1-4`, its `bytes` and, per tier, its `polygons` and `points`, and `tile`, which only a cell built before
tiles may lack. A split cell's entry SHALL hold the same with `quarters` in place of `layers`.

#### Scenario: A whole cell's entry

- **WHEN** cell `158_-425` is built whole from one lidar project
- **THEN** its tile index's `cells` maps it to an object of exactly `recipe`, `built`, `sources`, `projects`, `layers` and `tile`, `layers` holding all three layers

#### Scenario: A Canadian project id

- **WHEN** an `hrdem` cell's entry lists project `BC-Example_2019-1m`
- **THEN** the deploy job and the live tile-index check accept it

#### Scenario: A split cell's tile

- **WHEN** cell `158_-425` is built split
- **THEN** its tile index's `quartered` entry has `tile` beside `quarters`, and no quarter's entry has `tile`

#### Scenario: A live entry from before tiles

- **WHEN** the live tile index lists a cell with no `tile`
- **THEN** the plan and deploy jobs read it as valid

#### Scenario: A build job's entry without a tile

- **WHEN** a build job's `entry.json` has no `tile`
- **THEN** the deploy job fails and nothing is deployed

### Requirement: The site carries its sources notice

`LICENSE.txt` SHALL name USGS 3DEP (public domain) and NRCan's HRDEM and MRDEM, with the Open Government
Licence – Canada's statement "Contains information licensed under the Open Government Licence – Canada."
and a link to it, list every lidar project the built cells list, in one list, and link this repository.
The manifest's `attribution` SHALL credit USGS 3DEP and NRCan's HRDEM and MRDEM.

#### Scenario: The pilot's notice

- **WHEN** the Dillon cell is built from three lidar projects
- **THEN** `LICENSE.txt` lists those three projects

#### Scenario: A split cell's projects

- **WHEN** the only built cell is split and was built from two lidar projects
- **THEN** `LICENSE.txt` lists those two projects

#### Scenario: A Canadian cell's credit

- **WHEN** a built cell of an `hrdem` area used project `BC-Example_2019-1m`
- **THEN** `LICENSE.txt` holds the Open Government Licence – Canada's statement, names HRDEM and MRDEM and
  lists that project, and `manifest.json`'s `attribution` names USGS 3DEP, HRDEM and MRDEM

### Requirement: An oversize 2 m layer is left out of its cell

When a split cell's quarter's `t0-2m` file would still be over 20 MiB of gzip or 64 MiB of JSON, the
build job SHALL write that quarter without the file, log a GitHub `::warning::` annotation naming the
cell, the quarter and the layer, and count the cell as built. A quarter's `t0-3m` or `t1-4` file over
either limit SHALL fail its cell. A whole cell's layer SHALL never be left out for its size: the cell is split. The
limits are those the deploy job checks; this rule changes none of them.

#### Scenario: A 2 m layer too large to publish

- **WHEN** a cell's `t0-2m` file would be 24 MB of gzip, and its other two layers are 5 MB each
- **THEN** the cell is split into its four quarters, and no layer is left out where its quarter's file fits

#### Scenario: A 2 m layer whose JSON is too large

- **WHEN** a cell's `t0-2m` file would be 15 MB of gzip unpacking to 70 MB of JSON
- **THEN** the cell is split, as above

#### Scenario: A 3 m layer too large to publish

- **WHEN** a cell's `t0-3m` file would be 24 MB of gzip
- **THEN** the cell is split, as above, where it used to fail

#### Scenario: A zoomed-out layer whose JSON is too large

- **WHEN** a cell's `t1-4` file would be 15 MB of gzip unpacking to 70 MB of JSON
- **THEN** the cell is split, as above, where it used to fail

#### Scenario: A quarter's 2 m layer still too large

- **WHEN** a split cell's quarter `316_-850` would have a 22 MB `t0-2m` file, and every other file is under 10 MB
- **THEN** that quarter's folder holds `t0-3m.json.gz` and `t1-4.json.gz` but no `t0-2m.json.gz`, its
  entry marks that `t0-2m` left out, the job logs a warning naming the cell, `316_-850` and `t0-2m`,
  and the job doesn't fail

#### Scenario: A quarter's 3 m layer too large

- **WHEN** a split cell's quarter would have a 24 MB `t0-3m` file
- **THEN** the cell fails, the build job leaves it out of the artifact, and the job ends red

#### Scenario: A quarter's zoomed-out layer whose JSON is too large

- **WHEN** a split cell's quarter would have a `t1-4` file of 15 MB unpacking to 70 MB of JSON
- **THEN** the cell fails, the build job leaves it out of the artifact, and the job ends red

#### Scenario: A whole hrdem cell with no lidar

- **WHEN** an `hrdem` cell with no lidar and polygons in `t0-3m` is built whole
- **THEN** its `t0-2m` is left out as "An hrdem cell with no lidar leaves out its 2 m layer" says, and it
  is not split for that

## REMOVED Requirements

### Requirement: Elevation in an hrdem area comes from NRCan lidar only

**Reason**: The owner decided to fill BC's gaps from MRDEM-30 (supersedes ADR 0036).
**Migration**: "Elevation in an hrdem area comes from NRCan lidar, then MRDEM-30" and "An hrdem entry
records its MRDEM-30 share and its projects".

### Requirement: An hrdem cell with no lidar project is built empty without reading elevation

**Reason**: Such a cell is now built from MRDEM-30.
**Migration**: "An hrdem cell with no lidar project is built from MRDEM-30 alone".

### Requirement: The catalogue must answer before a cell is built empty

**Reason**: No cell is built empty for want of lidar any more; the same checks now guard a cell built
without lidar.
**Migration**: "The catalogue must answer before a cell is built without lidar".
