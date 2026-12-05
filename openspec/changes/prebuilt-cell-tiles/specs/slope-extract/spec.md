## ADDED Requirements

### Requirement: A cell with polygons has a compiled tile

The build job SHALL write, for each cell whose `t0-3m` or `t1-4` holds a polygon, unless left out or
failed as below, `cells/<cell>/tile.img`:
its compiled tile (not the 2° index tile): a Garmin IMG compiled by mkgmap from `t0-3m`'s polygons, then
`t1-4`'s, each layer a split cell's quarters by qrow then qcol, each file's polygons in its order.
`t0-2m` SHALL never be in a compiled tile. A cell whose `t0-3m` and `t1-4` hold no polygon SHALL have no
compiled tile and no file.

#### Scenario: A whole cell's tile

- **WHEN** cell `158_-425` is built whole with polygons in `t0-3m` and `t1-4`
- **THEN** its folder holds `tile.img`, a Garmin IMG holding those polygons and none of `t0-2m`'s

#### Scenario: A split cell's one tile

- **WHEN** cell `158_-425` is built split into its four quarters
- **THEN** its folder holds one `tile.img` beside `entry.json` and the quarter folders, holding every
  quarter's `t0-3m` and `t1-4` polygons, and no quarter folder holds a tile

#### Scenario: A flat cell has no tile

- **WHEN** a cell on the plains has no slope over 27°, so its `t0-3m` and `t1-4` hold no polygon
- **THEN** its folder holds no `tile.img`, and its entry gives `tile` `bytes` 0

### Requirement: A tile draws each tier at its own level

The tile's Polish source SHALL have `ID` the cell's map number, `Name` `Slope <cell>`, `Transparent=Y`, `Routing=N`, six levels of 24, 23, 22, 21, 20 and 19
bits, and per polygon one `[POLYGON]` with no label, `EndLevel` its tier, and one `Data<tier>` line per
ring, outer first, in degrees to 6 decimals.

#### Scenario: A tier-1 polygon with a hole

- **WHEN** a cell's `t1-4` holds, in tier `1` class `40`, one polygon of an outer ring and one hole
- **THEN** its Polish source holds one `[POLYGON]` with `Type=0x10F08`, `EndLevel=1`, two `Data1=` lines
  (outer first) and no `Label`

#### Scenario: A point in degrees

- **WHEN** a ring's first point is (1,864,135, −4,939,958) in map units
- **THEN** its `Data` line starts `(39.999998,-105.999999)`: each unit times 360 / 2^24, to 6 decimals

### Requirement: A tile's polygons carry their class's type code

Each polygon's `Type` SHALL be, by tier and class: tier 0: 27 0x10F06, 30 0x10F10, 32 0x10F01, 35 and 40
0x10F02, 45 0x10F03, 50 0x10F04, 55 and 60 0x10F05; tier 1: 35 0x10F07, 40 0x10F08, 45 0x10F09, 55
0x10F0A; tiers 2 and 3: 35 0x10F0C, 40 0x10F0D, 45 0x10F0E; tier 4: 30 0x10F0F. A class the table
doesn't give SHALL fail the cell.

#### Scenario: A cliff in tier 0

- **WHEN** a cell's `t0-3m` holds a polygon in tier `0` class `60`
- **THEN** its `[POLYGON]` has `Type=0x10F05` and `EndLevel=0`

#### Scenario: A class the table doesn't give

- **WHEN** the tile writer is given tier `2` class `30`
- **THEN** the cell fails and keeps its previous files

### Requirement: A tile is compiled with fixed options

mkgmap SHALL compile a tile with no TYP and no `--gmapsupp`, with `--mapname` the cell's map number,
`--description` `Slope <cell>`, `--family-id=65300`, `--product-id=1`, `--series-name=slope-shading`,
`--family-name=Custom Maps`, `--draw-priority=31`, `--add-pois-to-areas`, `--index`,
`--remove-short-arcs`, `--code-page=1252` and `--product-version` its `built` date's ISO week-year's last two digits × 100 + ISO week. A map number SHALL be `7`, the row + 360 in 3 digits, the
column + 720 in 4.

#### Scenario: A cell's map number

- **WHEN** cell `158_-425` is compiled
- **THEN** mkgmap is given `--mapname=75180295` and `--description=Slope 158_-425`

#### Scenario: The southwest corner of the grid

- **WHEN** cell `-360_-720` is compiled
- **THEN** its map number is `70000000`

#### Scenario: The Map Version

- **WHEN** a cell is built on 2026-12-05, in ISO week 49 of 2026
- **THEN** mkgmap is given `--product-version=2649`

#### Scenario: The Map Version at New Year

- **WHEN** a cell is built on 2027-01-01, in ISO week 53 of ISO week-year 2026
- **THEN** mkgmap is given `--product-version=2653`

### Requirement: A compile the runner fails fails its cell

A cell SHALL fail, keeping its previous files, when its mkgmap run lasts longer than 10 minutes, which
ends it; when Java can't be started; when the run is ended by a signal; or when it exits with an error
before mkgmap printed its version line (`Mkgmap version`), as when the JVM can't reserve its heap.

#### Scenario: A compile that hangs

- **WHEN** mkgmap is still running 10 minutes after it started
- **THEN** it is ended, the cell fails, and the job goes on to its next cell

#### Scenario: The JVM doesn't start mkgmap

- **WHEN** Java exits with status 1 and no `Mkgmap version` line, having failed to reserve its heap
- **THEN** the cell fails and keeps its previous files, and the next run builds it again

#### Scenario: Killed for memory

- **WHEN** the mkgmap run is killed by signal 9
- **THEN** the cell fails and keeps its previous files

#### Scenario: No Java

- **WHEN** the Java the build job is given doesn't exist
- **THEN** the cell fails and keeps its previous files

### Requirement: A compiled tile that fails or is too large is left out

When mkgmap, having printed its version line, exits with an error, or writes no tile, or writes one over
20 MiB, the build job SHALL publish
the cell without a compiled tile, its entry giving `tile` `bytes` 0 and the current compiled-tile
version, and log a GitHub `::warning::` annotation naming the cell.

#### Scenario: mkgmap fails

- **WHEN** mkgmap prints its version line, then exits with status 1 on a cell's Polish source
- **THEN** the cell is published with its layer files, no `tile.img` and `tile` `bytes` 0, and the job
  logs a warning naming the cell

#### Scenario: No tile written

- **WHEN** mkgmap exits with status 0 but writes no tile
- **THEN** the cell is published without a compiled tile, as above

#### Scenario: A tile too large

- **WHEN** a cell's compiled tile is 21 MiB
- **THEN** its folder holds its layer files and no `tile.img`, its entry gives `tile` `bytes` 0, and the
  job logs a warning naming the cell; the next run doesn't build it again for its compiled tile

### Requirement: mkgmap is vendored and checked before every compile

The repository SHALL hold mkgmap r4923 and its library jars in `tools/mkgmap/`, with their licence texts
and a NOTICE naming each jar's source, and pin each jar's SHA-256. The build job SHALL check every
jar against its pin before each compile and fail the cell, compiling nothing, on any difference.

#### Scenario: A changed jar

- **WHEN** a byte of `tools/mkgmap/lib/osmpbf-1.3.3.jar` differs from the pinned file
- **THEN** no tile is compiled, and the cell fails with a message naming the jar

#### Scenario: Where the source is

- **WHEN** someone reads `tools/mkgmap/NOTICE`
- **THEN** it names mkgmap svn revision 4923, OSM-binary tag v1.3.3, protobuf-java 2.5.0 and
  mkgmap's fastutil 6.5.15 build, and each jar's licence file is beside it

### Requirement: A tile passes the deploy job's checks only as an IMG of its entry's size

Wherever the deploy job checks a cell's files, a `tile.img` SHALL be checked by this instead of the
slope-cell form, and pass only when it is a regular file of exactly the bytes the cell's entry gives `tile`, at most 20 MiB, with `DSKIMG` at
offset 0x10. A cell's compiled tile SHALL be its folder's `tile.img`, there exactly when its entry gives `tile` bytes above 0.

#### Scenario: Not an IMG

- **WHEN** a build job uploads a `tile.img` holding an HTML page, of the size its entry gives
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A tile its entry doesn't give

- **WHEN** a cell's entry gives `tile` `bytes` 0 and its folder holds a `tile.img`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A kept tile read back

- **WHEN** Cloudflare lacks a kept cell's tile hash, and the live site serves that path with bytes of
  its entry's size, with `DSKIMG` at offset 0x10, that hash to its `hashes.json` entry
- **THEN** the deploy job uploads it and creates the deployment

### Requirement: A cell's entry gives its compiled tile

An entry's `tile` SHALL hold exactly `bytes`, its compiled tile's size or 0 for none, and `version`, a
positive integer: the compiled-tile version it was built with (not the index tile's format version). A tile index entry may lack `tile` (a cell built before
tiles); a build job's entry SHALL have it.

#### Scenario: A cell's tile entry

- **WHEN** cell `158_-425` is built with a compiled tile of 3,000,000 bytes and the compiled-tile version is 1
- **THEN** its entry's `tile` is `{"bytes": 3000000, "version": 1}`

#### Scenario: A tile entry with a stray key

- **WHEN** a build job's entry gives `tile` `{"bytes": 0, "version": 1, "url": "x"}`
- **THEN** the deploy job fails and nothing is deployed

### Requirement: A cell lacks its compiled tile until built with the current compiled-tile version

The plan job SHALL read a cell as without its compiled tile when its entry has no `tile` and its `t0-3m`
or `t1-4` (a split cell's in any quarter) counts a polygon, or has a `tile` of a `version` other than the
current compiled-tile version. A cell whose `t0-3m` and `t1-4` count no polygon SHALL need none, whatever
its `tile`.

#### Scenario: A cell from before this change

- **WHEN** a tile index lists a cell built today with the current recipe, polygons in `t0-3m`, and no `tile`
- **THEN** the run builds it again

#### Scenario: A flat cell from before this change

- **WHEN** a tile index lists a split cell built today with the current recipe, every quarter's `t0-3m` and `t1-4` empty, and no `tile`
- **THEN** the run doesn't build it

#### Scenario: A compiled tile of an older version

- **WHEN** a tile index lists a cell whose `tile` is `{"bytes": 3000000, "version": 1}`, and the current compiled-tile version is 2
- **THEN** the run builds it again

#### Scenario: A flat cell with the current compiled-tile version

- **WHEN** a tile index lists a cell built today with the current recipe and `tile` `{"bytes": 0, "version": 1}`, and the current compiled-tile version is 1
- **THEN** the run doesn't build it

## MODIFIED Requirements

### Requirement: A cell is three gzip JSON layer files

A cell SHALL be published as `cells/<cell>/t0-3m.json.gz`, `t0-2m.json.gz` and `t1-4.json.gz`,
each unless left out or empty: gzip JSON with `format` `slope-cell`, `version` 1, `cell`, `layer`, and `tiers` mapping a
tier to its classes. A class SHALL map to polygons, each a list of rings, outer first. A ring SHALL be
integers: its first point in 24-bit map units (lat, lon), then each next point's difference, at least 3
points, closed implicitly. A split cell's files SHALL be its quarters'.

#### Scenario: A ring

- **WHEN** a ring has points (100, 200), (103, 199), (101, 190) in map units
- **THEN** it is written `[100, 200, 3, -1, -2, -9]`

#### Scenario: The same cell builds to the same bytes

- **WHEN** a cell is built twice from the same DEM
- **THEN** its layer files are byte for byte the same; its `tile.img` need not be, since mkgmap writes
  the time of the compile into it

### Requirement: The deploy job accepts only well-formed cells

The deploy job SHALL fail, publishing nothing, when:
- an artifact holds anything but `jobs.txt`, an optional `failed.json` and one folder per listed cell
- a whole cell's folder holds anything but `entry.json`, `tile.img` and the layers its entry gives a size above 0
- any of these files is not regular, or over 20 MiB
- a layer file isn't exactly the slope-cell form of its path (classes per tier, points within its cell or
  quarter), or `entry.json` holds keys or values an entry may not hold

#### Scenario: A hostile artifact

- **WHEN** a build job uploads an `index.html` beside its cells
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A symbolic link

- **WHEN** a layer file is a symbolic link
- **THEN** the deploy job fails

#### Scenario: A stray key

- **WHEN** a cell file carries an extra top-level key
- **THEN** the deploy job fails

#### Scenario: A left-out layer's file is there anyway

- **WHEN** a cell's entry marks `t0-2m` left out but its folder holds a `t0-2m.json.gz`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A layer missing without the marker

- **WHEN** a cell's folder lacks `t0-2m.json.gz` and its entry gives `t0-2m` a size above 0
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A tile missing

- **WHEN** a cell's entry gives `tile` 3,000,000 bytes and its folder holds no `tile.img`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A tile as a symbolic link

- **WHEN** a cell's `tile.img` is a symbolic link to a valid tile
- **THEN** the deploy job fails and nothing is deployed

### Requirement: The deploy job accepts only well-formed split cells

A split cell's `entry.json` SHALL have `quarters` and no `layers`, a whole cell's `layers` and no
`quarters`. A split cell's folder SHALL hold exactly `entry.json`, any `tile.img` and its four quarter
folders, none a link, each holding exactly the layers its quarter gives a size above 0. Each quarter file SHALL pass a whole
cell's checks against its quarter's id and bounds, to the same tolerance, and be the size its entry
gives. The deploy job SHALL fail, publishing nothing, otherwise.

#### Scenario: A quarter's point in the next quarter

- **WHEN** a quarter file of a split cell holds a point 100 map units inside another quarter of the same cell
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A whole-cell file beside the quarters

- **WHEN** a split cell's folder also holds a `t1-4.json.gz` of the whole cell
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A quarter folder that is a link

- **WHEN** a split cell's quarter folder `316_-850` is a symbolic link to a folder of valid files
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: An entry with both forms

- **WHEN** a build job's `entry.json` has both `layers` and `quarters`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A quarter file naming another quarter

- **WHEN** the file in quarter folder `316_-850` gives `quarter` `317_-850`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A tile inside a quarter

- **WHEN** a split cell's quarter folder `316_-850` holds a `tile.img`
- **THEN** the deploy job fails and nothing is deployed

### Requirement: The site holds at most 19,000 files

The deploy job SHALL fail before the deployment is created when its manifest would name more than
19,000 files, `hashes.json` counted and `_headers`, which it doesn't name, not.

#### Scenario: Too many files

- **WHEN** the deployment's manifest would name 19,001 files
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: Counting a split cell's files

- **WHEN** a tile has one whole cell and one split cell with one quarter's `t0-2m` left out, each with a compiled tile
- **THEN** the site's file count includes 4 files for the whole cell and 12 for the split one

#### Scenario: Counting the hashes file

- **WHEN** the deployment's manifest would name 18,999 files besides `hashes.json`
- **THEN** it names 19,000 files, and the deploy goes ahead

### Requirement: Files keep their content types

Every file the deploy job uploads SHALL carry the content type wrangler gave it: `application/gzip`
for `.gz`, `application/json` for `.json`, `text/html` for `.html`, `text/plain` for `.txt` and
`application/octet-stream` for `.img`.

#### Scenario: A cell file's type

- **WHEN** a run uploads `cells/158_-425/t1-4.json.gz` and `manifest.json`
- **THEN** they are sent as `application/gzip` and `application/json`

#### Scenario: A tile's type

- **WHEN** a run uploads `cells/158_-425/tile.img`
- **THEN** it is sent as `application/octet-stream`

### Requirement: A built cell's entry gives its build and its layers

A whole cell's entry in a tile index SHALL hold exactly `recipe`, `built` (YYYY-MM-DD), `sources` (the
`lidar`, `dem10m` and `none` fractions), `projects` (the lidar projects meeting its frame, ids of 1 to 100 letters, digits, `_` and `-`), `layers`: for each of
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

### Requirement: A run builds missing and stale cells, at most 48

The plan job SHALL read the live manifest and tile indexes and choose, the areas in list order and each
area's coverage in order, each covered cell once that its tile's `cells` and `quartered` don't list, lists with another recipe
number, lists as built more than 300 days ago, or lists whole with `t0-2m` left out (not empty), or lists without its compiled tile, at most
48, in jobs of 3 cells. With none to
build, no build job SHALL run, nor a deploy job unless the live manifest is version 1.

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

### Requirement: The manifest lists quartered cells apart from whole ones

Each tile index SHALL have `quartered` (possibly empty) beside `cells`, mapping each split cell to its
`recipe`, `built`, `sources`, `projects`, `tile` (as a whole cell's) and `quarters`: exactly its four, qrow then qcol, each with exactly
`layers`, counted and checked as a whole cell's are, the left-out marker's rules included. A
`quartered` entry SHALL have no `layers`, and a `cells` entry no `quarters`. A cell SHALL be in at
most one of `cells` and `quartered`.

#### Scenario: A region with one split cell

- **WHEN** a run publishes `158_-424` whole and `158_-425` split
- **THEN** their tile index's `cells` lists `158_-424` only, and its `quartered` maps `158_-425` to an entry
  whose `quarters` holds `316_-850`, `316_-849`, `317_-850` and `317_-849`, each with per-layer `bytes`
  and per-tier `polygons` and `points`

#### Scenario: No split cell

- **WHEN** a tile has no split cell
- **THEN** its `quartered` is `{}`

#### Scenario: A cell listed both ways

- **WHEN** a live tile index lists a cell in both `cells` and `quartered`
- **THEN** the plan job fails with "the live manifest is not valid" and nothing is built

#### Scenario: A quartered cell missing a quarter

- **WHEN** a build job's entry for a split cell lists three quarters
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: Quarters out of order

- **WHEN** a live tile index's `quartered` entry lists `316_-849` before `316_-850`
- **THEN** the plan job fails with "the live manifest is not valid" and nothing is built

#### Scenario: A live entry with both forms

- **WHEN** a live tile index's `quartered` entry for a cell also has `layers`
- **THEN** the plan job fails with "the live manifest is not valid" and nothing is built

#### Scenario: The marker on a quarter's zoomed-out layer

- **WHEN** a live tile index gives a quarter's `t1-4` `bytes` 0 with tier `0` counted
- **THEN** the plan job fails with "the live manifest is not valid" and nothing is built

#### Scenario: A live manifest from before this change

- **WHEN** the live manifest is version 1 and its regions have no `quartered` key
- **THEN** the plan and deploy jobs read it as a manifest with no split cell
