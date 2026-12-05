---
status: accepted
date: 2026-12-05
decision-makers: the owner (confirmed 2026-12-05, after the first spec review); Claude (proposed)
---
# The compiled tile's contract: map number, `tile` entry, mkgmap options and Map Version

## Context and Problem Statement

The reader joins a downloaded tile into its own map, so what the tile carries and where its entry sits
are a contract between both repositories. The first spec review flagged these as Claude's choices that
were really the owner's.

## Considered Options

- Map number: `7RRRCCCC` (row + 360, column + 720); a counter; a hash
- `tile` entry: at the cell level of an entry, whole or split; inside each quarter
- `--product-version`: the ISO week of the cell's `built` date; mkgmap's default; a fixed value
- `--area-name`: passed (the reader's marker); not passed

## Decision Outcome

Chosen (owner, 2026-12-05):
- **Map number `7RRRCCCC`**: unique per cell, the eight digits mkgmap requires, computable by the reader
  (which must stage a tile as `<map number>.img` to join it). Also the Polish `ID`; `Name` and
  `--description` are `Slope <cell>`.
- **`tile` = exactly `{bytes, version}` at the cell level**, never in a quarter: one tile per cell, and
  the reader ignores unknown keys on a cell's entry but refuses them inside a quarter's.
- **Options from the spike:** `--family-id=65300`, `--product-id=1`, `--series-name=slope-shading`,
  `--family-name=Custom Maps`, `--draw-priority=31`, `--add-pois-to-areas`, `--index`,
  `--remove-short-arcs`, `--code-page=1252`; no TYP, no `--gmapsupp`, no `--area-name`.
- **`--product-version` = the ISO week-year's last two digits × 100 + ISO week of `built`**, as the reader
  numbers its own maps (owner's answer to the design's open question).
- **Polish:** `Transparent=Y`, `Routing=N`, levels 24–19 bits, `EndLevel` = tier, one `Data<tier>` line per
  ring, no label, the reader's type code per tier and class.

### Consequences

- Good, because the reader can derive everything it needs from the cell id and entry.
- Bad, because changing any of it is a change in both repositories and a new tile version (ADR 0046).
