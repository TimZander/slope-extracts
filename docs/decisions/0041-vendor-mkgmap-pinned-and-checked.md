---
status: accepted
date: 2026-12-05
decision-makers: the owner
---
# Vendor mkgmap r4923 and its jars, pinned by SHA-256 and checked before every compile

## Context and Problem Statement

Change prebuilt-cell-tiles compiles each cell's polygons into a Garmin IMG tile in the build job. That
needs mkgmap, a Java program, on a runner whose workflow allows only GitHub's checkout and artifact
actions and installs nothing it hasn't pinned. The reader compiles with mkgmap r4923, so the same
version should compile the tiles.

## Considered Options

- Vendor `mkgmap.jar` r4923 and its library jars in the repository, pin their SHA-256, check them before
  each compile, with their licences and a NOTICE giving their source
- Download mkgmap in each build job from mkgmap.org.uk
- Build mkgmap from source in the job

## Decision Outcome

Chosen option: "vendor and pin" (owner, 2026-12-05): `tools/mkgmap/` holds `mkgmap.jar` (sha256
`2c7323dd…0837`), `lib/fastutil-6.5.15-mkg.1b.jar` (Apache-2.0), `lib/osmpbf-1.3.3.jar` (LGPL-3) and
`lib/protobuf-java-2.5.0.jar` (BSD-3). `slope_extracts/tile.py` pins all four and checks them before
every compile; a mismatch fails the cell and compiles nothing. `tools/mkgmap/NOTICE` names the sources
(svn -r 4923 of `http://svn.mkgmap.org.uk/mkgmap/trunk`, mirrored at github.com/openstreetmap/mkgmap;
OSM-binary tag v1.3.3; protobuf v2.5.0) beside each licence text (and GPL-3, which LGPL-3 supplements).
Java is the runner image's own Java 17, checked by a step before any cell is built.

### Consequences

- Good, because no host is trusted per run, and a tile compiles exactly as the reader's would.
- Good, because a changed jar can't run: the hash check comes before any `java` call.
- Bad, because 2.4 MB of binaries sit in the repository, and the GPL-2 mkgmap is redistributed, so the
  NOTICE must keep pointing at its source.
- Bad, because Java itself is unpinned (a runner-image change would show as failed compiles; ADR 0047
  makes those fail the cell, not leave its tile out).
