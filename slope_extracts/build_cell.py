"""Builds one cell's three layer files and its entry.

    python -m slope_extracts.build_cell <cell-id> --out <dir> [--dem <GeoTIFF> ...]

Writes <dir>/<cell>/{t0-3m,t0-2m,t1-4}.json.gz, <dir>/<cell>/tile.img (see tile.py) and
<dir>/<cell>/entry.json; a layer with no polygon has no file, its entry EMPTY. When any of those files
would be over the deploy job's limits, the cell is split instead: <dir>/<cell>/<quarter>/<layer>.json.gz
for its four 0.125-degree quarters, each the cell's polygons clipped to the quarter. A quarter's t0-2m
still over a limit is left out (no file; its entry is LEFT_OUT); a quarter's other layer over one fails
the cell, and a failed cell leaves no folder. With --dem, the given
files are the only elevation source (tests and local runs); without it the cell reads USGS 3DEP
lidar found through the TNM Access API, and the ~10 m DEM where lidar has a gap.

A cell is built from its id alone, with no region, so the same entry point can build a cell asked for
on demand later.
"""
import argparse
import copy
import datetime
import json
import os
import shutil
import sys
import time

from rasterio import Affine
from rasterio.warp import transform_bounds

from . import cellfile, classes, dem, grid, publish, recipe, site, sources, tile

# The deploy job's limits per layer file: gzip bytes, and JSON bytes unpacked.
MAX_FILE_BYTES = publish.MAX_FILE_BYTES
MAX_JSON_BYTES = publish.MAX_CELL_JSON
# The only layer that may be left out, and its entry when it is: no file, nothing counted.
OPTIONAL_LAYER = 't0-2m'
LEFT_OUT = {'bytes': 0, 'tiers': {'0': {'polygons': 0, 'points': 0}}}
# A layer with no polygon: no file either (a layer file is never 0 bytes).
EMPTY = {'bytes': 0, 'tiers': {}}


def _layer_bands(z, transform, crs, cell_id, p):
    cls = classes.classify(z, p['res'], p['edges'], p['sieve'])
    return classes.polygons(cls, transform, crs, cell_id, p['edges'], p['keep'], p['simplify'], p['min_area'])


def build(cell_id, out_dir, dem_paths=None, log=print, today=None, source='3dep'):
    grid.parse_cell(cell_id)
    if source not in ('3dep', 'hrdem'):
        raise ValueError(f'cell {cell_id}: unknown source {source!r}')
    t_start = time.monotonic()
    if dem_paths:
        lidar, fallback, projects = list(dem_paths), [], []
    else:
        # the buffered frame in lon/lat: every tile touching it is read
        crs, ft, width, height = dem.utm_frame(cell_id, 2.0)
        lb = transform_bounds(crs, 'EPSG:4326', ft.c, ft.f - height * 2.0, ft.c + width * 2.0, ft.f)
        if source == 'hrdem':
            # NRCan's lidar only, no fill ("Elevation in an hrdem area comes from NRCan lidar only"); the
            # mosaic search must answer before no project can mean no lidar.
            lidar = sources.hrdem_tiles(lb[1], lb[0], lb[3], lb[2])
            projects = sources.hrdem_projects(lb[1], lb[0], lb[3], lb[2])
            fallback = []
            if not projects:
                sources.hrdem_probe()
                log(f'{cell_id}: no NRCan lidar project meets the frame: built empty, nothing read')
                return _write_empty(cell_id, out_dir, today)
        else:
            tiles = sources.lidar_tiles(lb[1], lb[0], lb[3], lb[2])
            lidar = [t['url'] for t in tiles]
            projects = sorted({t['project'] for t in tiles})
            fallback = sources.dem10m_tiles(lb[1], lb[0], lb[3], lb[2])
        log(f'{cell_id}: {len(lidar)} lidar tile(s) from {", ".join(projects) or "no project"}')

    exists = None if dem_paths else _http_exists
    z2, t2, crs, fractions = dem.elevation_2m(cell_id, lidar, fallback, exists=exists)
    log(f'{cell_id}: 2 m mosaic {z2.shape}, lidar {fractions["lidar"]:.1%}, 10 m {fractions["dem10m"]:.1%}, '
        f'none {fractions["none"]:.1%}')

    cliffs = _layer_bands(z2, t2, crs, cell_id, recipe.TIER0_CLIFFS)
    bands2 = _layer_bands(z2, t2, crs, cell_id, recipe.TIER0_BANDS_2M)
    tier1_cliffs = _layer_bands(z2, t2, crs, cell_id, recipe.LOW_TIERS[0]['cliffs'])
    z3, t3 = dem.resample(z2, t2, crs, 3.0)
    del z2
    bands3 = _layer_bands(z3, t3, crs, cell_id, recipe.TIER0_BANDS_3M)

    low = {}
    for p in recipe.LOW_TIERS:
        k = p['factor']
        zk = dem.block_mean(z3, k)
        tk = t3 @ Affine.scale(k)
        polys = _layer_bands(zk, tk, crs, cell_id, dict(p, res=3.0 * k))
        if p['cliffs']:
            polys.update(tier1_cliffs)
        low[p['tier']] = polys
    del z3

    tiers = {
        't0-3m': {0: {**bands3, **cliffs}},
        't0-2m': {0: {**bands2, **cliffs}},
        't1-4': low,
    }
    cell_dir = os.path.join(out_dir, cell_id)
    os.makedirs(cell_dir, exist_ok=True)
    try:
        encoded = {name: _encode(cellfile.build(cell_id, name, t)) for name, t in tiers.items()}
        over = {name: e[2] for name, e in encoded.items() if e[2]}
        if over:
            del encoded  # nothing whole-cell reaches the disk
            log(f'::warning::cell {cell_id}: written as four quarters: ' +
                '; '.join(f'{n} is {" and ".join(o)}' for n, o in over.items()))
            body = {'quarters': _write_quarters(cell_id, cell_dir, tiers, log)}
        else:
            body = {'layers': _write_whole(cell_dir, encoded)}
            del encoded
        built = (today or datetime.date.today()).isoformat()
        entry = {
            'cell': cell_id,
            'recipe': recipe.RECIPE,
            'built': built,
            'sources': fractions,
            'projects': projects,
            **body,
            'tile': _write_tile(cell_id, cell_dir, built, body, log),
        }
        with open(os.path.join(cell_dir, 'entry.json'), 'w') as fh:
            json.dump(entry, fh, indent=1)
            fh.write('\n')
    except BaseException:
        # a failed cell leaves no folder, so the deploy job keeps its previous files
        shutil.rmtree(cell_dir, ignore_errors=True)
        raise
    if 'layers' in entry:
        sizes = ', '.join(f'{n} {l["bytes"] / 1e6:.2f} MB' for n, l in entry['layers'].items())
    else:
        sizes = 'quarters ' + '; '.join(f'{q}: ' + ', '.join(f'{n} {l["bytes"] / 1e6:.2f} MB' for n, l in v['layers'].items())
                                        for q, v in entry['quarters'].items())
    log(f'{cell_id}: done in {time.monotonic() - t_start:.0f} s; {sizes}; tile {entry["tile"]["bytes"] / 1e6:.2f} MB')
    return entry


def _write_tile(cell_id, cell_dir, built, body, log):
    """Compiles the cell's tile from its written t0-3m and t1-4 files into tile.img; the entry's `tile`.
    A cell whose t0-3m and t1-4 hold no polygon has none (and no file)."""
    files = tile.source_files(cell_dir, body)
    size = 0
    if files:
        docs = (cellfile.loads(p.read_bytes()) for p in files)  # one file in memory at a time
        size = tile.compile_tile(cell_id, built, docs, os.path.join(cell_dir, tile.FILE_NAME), log=log)
    return {'bytes': size, 'version': tile.TILE_VERSION}


def _encode(doc):
    """(JSON, gzip bytes, [how it is over a limit]) of a layer document."""
    raw = cellfile.json_bytes(doc)
    data = cellfile.compress(raw)
    over = []
    if len(data) > MAX_FILE_BYTES:
        over.append(f'{len(data)} bytes, over the {MAX_FILE_BYTES}-byte limit per file')
    if len(raw) > MAX_JSON_BYTES:
        over.append(f'{len(raw)} bytes of JSON, over the {MAX_JSON_BYTES}-byte limit unpacked')
    return raw, data, over


def _empty(stats):
    """Whether a layer's tiers hold no polygon: it is published as no file (EMPTY)."""
    return not any(t['polygons'] for t in stats.values())


def _write_whole(cell_dir, encoded):
    layers = {}
    for name, (raw, data, _over) in encoded.items():
        stats = cellfile.stats(json.loads(raw))
        if _empty(stats):
            layers[name] = copy.deepcopy(EMPTY)
            continue
        with open(os.path.join(cell_dir, f'{name}.json.gz'), 'wb') as fh:
            fh.write(data)
        layers[name] = {'bytes': len(data), 'tiers': stats}
    return layers


def _write_quarters(cell_id, cell_dir, tiers, log):
    """Each layer's polygons clipped to the four quarters, written per quarter; {quarter: {"layers": ...}}."""
    qs = grid.quarters(cell_id)
    out = {q: {'layers': {}} for q in qs}
    for q in qs:
        os.makedirs(os.path.join(cell_dir, q))
    for name in recipe.LAYERS:
        cut = {t: classes.clip_to_quarters(cell_id, by_class) for t, by_class in tiers[name].items()}
        for q in qs:
            doc = cellfile.build(cell_id, name, {t: c[q] for t, c in cut.items()}, quarter=q)
            stats = cellfile.stats(doc)
            if _empty(stats):
                out[q]['layers'][name] = copy.deepcopy(EMPTY)
                continue
            raw, data, over = _encode(doc)
            if over:
                if name != OPTIONAL_LAYER:
                    raise RuntimeError(f'{cell_id}/{q}/{name} is ' + ' and '.join(over))
                log(f'::warning::cell {cell_id}: quarter {q}: layer {name} left out: it is {" and ".join(over)}; '
                    f'the quarter is published without it')
                out[q]['layers'][name] = copy.deepcopy(LEFT_OUT)
                continue
            with open(os.path.join(cell_dir, q, f'{name}.json.gz'), 'wb') as fh:
                fh.write(data)
            out[q]['layers'][name] = {'bytes': len(data), 'tiers': stats}
        del cut
    return out


def _write_empty(cell_id, out_dir, today=None):
    """An hrdem cell no lidar project meets: every layer empty, so its folder holds only entry.json."""
    cell_dir = os.path.join(out_dir, cell_id)
    os.makedirs(cell_dir, exist_ok=True)
    entry = {
        'cell': cell_id,
        'recipe': recipe.RECIPE,
        'built': (today or datetime.date.today()).isoformat(),
        'sources': {'lidar': 0, 'dem10m': 0, 'none': 1},
        'projects': [],
        'layers': {name: copy.deepcopy(EMPTY) for name in recipe.LAYERS},
        'tile': {'bytes': 0, 'version': tile.TILE_VERSION},
    }
    with open(os.path.join(cell_dir, 'entry.json'), 'w') as fh:
        json.dump(entry, fh, indent=1)
    return entry


def _http_exists(url):
    import urllib.request
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': sources.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def main(argv=None):
    """Cells are given as plain ids, as the workflow's plan lists them; the list as given is written to
    <out>/jobs.txt, which the deploy job checks the artifact against."""
    ap = argparse.ArgumentParser()
    ap.add_argument('cells', nargs='+')
    ap.add_argument('--out', required=True)
    ap.add_argument('--dem', action='append')
    ap.add_argument('--areas', default='areas.json')
    args = ap.parse_args(argv)
    try:
        cell_source = site.cell_sources(site.load_areas(args.areas))
    except (OSError, ValueError) as e:
        print(f'::error::the areas list is not valid: {e}', file=sys.stderr)
        return 1
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'jobs.txt'), 'w') as fh:
        fh.write(' '.join(args.cells) + '\n')
    failed = []
    for item in args.cells:
        c = item
        try:
            if c not in cell_source:
                raise ValueError(f'no area covers cell {c}')
            build(c, args.out, args.dem, source=cell_source[c])
        except Exception as e:  # one cell's failure leaves the others' files; named, then the run fails
            print(f'::error::cell {c} failed: {e}', file=sys.stderr)
            failed.append(c)
    if failed:
        with open(os.path.join(args.out, 'failed.json'), 'w') as fh:
            json.dump(failed, fh)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
