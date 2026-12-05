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
