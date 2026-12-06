# Lessons

## A Pages placeholder without a 404.html answers every path (2026-11-24)

The setup said "the first upload can be any placeholder file", and the first run failed: a Cloudflare
Pages project with no `404.html` treats itself as a single-page app and answers every missing path,
`manifest.json` included, with 200 and the placeholder's body. The pipeline was right to refuse it,
but the setup step had never been tried against a real project.

**Do differently:** when a pipeline's correctness rests on how a host answers a missing file, write
the setup step from a test against the real host (`curl -I` a path that doesn't exist), not from what
the host "should" do, and say what the placeholder must contain.

## A new reason to rebuild belongs in the requirement that lists the reasons (2026-12-05)

prebuilt-cell-tiles first added "cells built before tiles are built again" as a requirement of its own.
The plan requirement that lists every reason to build a cell was left alone, and three of its scenarios
("A flat cell", "Nothing left", "The first run on the grid") then said the opposite of the new rule for
the same entry. The spec review caught it as a blocker.

**Do differently:** when a change adds a case to a rule another requirement enumerates, modify that
requirement too: name the new case in its list and walk every one of its scenarios against the new rule.

## One word, two things: "tile" (2026-12-05)

The site already had "tiles" (the 2° index tiles, `tiles/<tile>/index.json`, `slope-tile` version 1)
when the change added a compiled Garmin "tile". The first drafts said "the tile version" and "its tile",
which a builder could read as the index tile's format version. The second spec review flagged it.

**Do differently:** before naming a new thing, grep the spec for the word; if it is taken, qualify it
from the first draft ("compiled tile", `tile.img`) rather than renaming after review.

## A job that hangs in silence: Python buffers when it isn't a terminal (2026-12-06)

A build job ran into its 5-hour limit on every run for five days with an empty log after the setup steps.
Python writes to a pipe in blocks, so every line the cells printed was lost when the job was killed, and
the log said nothing about which cell or stage had stopped. Reproducing it locally took hours.

**Do differently:** run Python unbuffered (`-u`) in every CI step whose progress matters, and put a time
limit on each unit of work smaller than the job's own, so one stuck unit names itself in the log.

## One polygon can cost hours: GEOS's simplify grows with holes (2026-12-06)

A 100 km² slope region became one polygon of 5.5 million points and 263,000 holes. Simplifying it took 35
minutes without keeping topology, far longer with it; repairing a ring-by-ring simplify took longer still.
Cells had built in minutes for months before one such region turned up.

**Do differently:** bound the size of what a geometry step is given (cut rasters into blocks before
polygonising) rather than trusting the data's usual shape, and time the worst case, not the typical one.

## A late scheduled run isn't a blocked one (2026-12-06)

After an Actions policy was added, no scheduled build run started for about two hours, and the policy
looked like the cause. A run dispatched by hand started at once, and a scheduled one started on its own
soon after: GitHub had only been slow to fire the schedule.

**Do differently:** before blaming a setting for missing scheduled runs, dispatch one by hand and wait a
few cron periods; GitHub delays and drops scheduled runs under load.
