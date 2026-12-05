## ADDED Requirements

### Requirement: A cell with polygons has a compiled tile

The build job SHALL write, for each cell whose `t0-3m` or `t1-4` holds a polygon, `cells/<cell>/tile.img`:
a Garmin IMG map tile compiled by mkgmap from those two layers' polygons, a split cell's quarters merged,
in the layers' order. `t0-2m` SHALL never be in a tile. A cell whose `t0-3m` and `t1-4` hold no
polygon SHALL have no tile and no file.

#### Scenario: A whole cell's tile

- **WHEN** cell `158_-425` is built whole with polygons in `t0-3m` and `t1-4`
- **THEN** its folder holds `tile.img`, a Garmin IMG holding those polygons and none of `t0-2m`'s

#### Scenario: A split cell's one tile

- **WHEN** cell `158_-425` is built split into its four quarters
- **THEN** its folder holds one `tile.img` beside `entry.json` and the quarter folders, holding every
  quarter's `t0-3m` and `t1-4` polygons, and no quarter folder holds a tile

#### Scenario: A flat cell has no tile

- **WHEN** a cell on the plains has no slope over 30°
- **THEN** its folder holds no `tile.img`, and its entry gives `tile` `bytes` 0

### Requirement: A tile draws each tier at its own level

The tile's Polish source SHALL have `Transparent=Y`, `Routing=N`, six levels of 24, 23, 22, 21, 20 and 19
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
`--remove-short-arcs` and `--code-page=1252`. A cell's map number SHALL be `7`, then its row + 360 in
three digits, then its column + 720 in four.

#### Scenario: A cell's map number

- **WHEN** cell `158_-425` is compiled
- **THEN** mkgmap is given `--mapname=75180295` and `--description=Slope 158_-425`

#### Scenario: The southwest corner of the grid

- **WHEN** cell `-360_-720` is compiled
- **THEN** its map number is `70000000`

### Requirement: A tile that doesn't compile fails its cell

A cell SHALL fail, keeping its previous files, when mkgmap exits with an error, writes no tile, or writes
one over 20 MiB.

#### Scenario: A tile too large

- **WHEN** a cell's compiled tile would be 21 MiB
- **THEN** the cell fails, its job ends red, and the live site keeps the cell's previous files

### Requirement: mkgmap is vendored and checked before every compile

The repository SHALL hold mkgmap r4923 and its library jars in `tools/mkgmap/`, with their licence texts
and a NOTICE naming their source revisions, and pin each jar's SHA-256. The build job SHALL check every
jar against its pin before each compile and fail the cell, compiling nothing, on any difference.

#### Scenario: A changed jar

- **WHEN** a byte of `tools/mkgmap/lib/osmpbf-1.3.3.jar` differs from the pinned file
- **THEN** no tile is compiled, and the cell fails with a message naming the jar

#### Scenario: Where the source is

- **WHEN** someone reads `tools/mkgmap/NOTICE`
- **THEN** it names mkgmap svn revision 4923 and OSM-binary tag v1.3.3, and each jar's licence file
  is beside it

### Requirement: A tile passes the deploy job's checks only as an IMG of its entry's size

Wherever the deploy job checks a cell's files, a `tile.img` SHALL pass the cell-file checks only when it
is a regular file of exactly the bytes the cell's entry gives `tile`, at most 20 MiB, with `DSKIMG` at
offset 0x10. A cell's tile SHALL be its folder's `tile.img`, there exactly when its entry gives `tile` bytes above 0.

#### Scenario: Not an IMG

- **WHEN** a build job uploads a `tile.img` holding an HTML page, of the size its entry gives
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A tile its entry doesn't give

- **WHEN** a cell's entry gives `tile` `bytes` 0 and its folder holds a `tile.img`
- **THEN** the deploy job fails and nothing is deployed

#### Scenario: A kept tile read back

- **WHEN** Cloudflare lacks a kept cell's tile hash, and the live site serves that path with bytes of
  its entry's size, starting with an IMG header, that hash to its `hashes.json` entry
- **THEN** the deploy job uploads it and creates the deployment

### Requirement: A cell's entry gives its tile

An entry's `tile` SHALL hold exactly `bytes`, the tile's size or 0 for no tile, and `version`, a positive
integer: the tile version it was built with. A tile index entry may lack `tile` (a cell built before
tiles); a build job's entry SHALL have it.

#### Scenario: A cell's tile entry

- **WHEN** cell `158_-425` is built with a tile of 3,000,000 bytes and the tile version is 1
- **THEN** its entry's `tile` is `{"bytes": 3000000, "version": 1}`

#### Scenario: A tile entry with a stray key

- **WHEN** a build job's entry gives `tile` `{"bytes": 0, "version": 1, "url": "x"}`
- **THEN** the deploy job fails and nothing is deployed

### Requirement: Cells built before tiles are built again

The plan job SHALL also choose, within the same 48 and order, each covered cell its tile index lists
whose entry has no `tile` or a `tile` of a `version` other than the current tile version.

#### Scenario: A cell from before this change

- **WHEN** a tile index lists a cell built today with the current recipe and no `tile`
- **THEN** the run builds it again

#### Scenario: A flat cell with the current tile version

- **WHEN** a tile index lists a cell built today with the current recipe and `tile` `{"bytes": 0, "version": 1}`, and the current tile version is 1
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
- a whole cell's folder holds anything but `entry.json`, its tile and the layers its entry gives a size above 0
- any of these files is not regular, or is over 20 MiB
- a file is not exactly the slope-cell form of its path (classes per tier, points within its cell or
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
`quarters`. A split cell's folder SHALL hold exactly `entry.json`, its tile and its four quarter folders, real
folders, not links, each holding exactly the layers its quarter gives a size above 0. Each quarter file SHALL pass a whole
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

- **WHEN** a tile has one whole cell and one split cell with one quarter's `t0-2m` left out, each with a tile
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
`t0-3m`, `t0-2m` and `t1-4`, its `bytes` and, per tier, its `polygons` and `points`, and `tile`. A split cell's entry SHALL
hold the same with `quarters` in place of `layers`.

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
