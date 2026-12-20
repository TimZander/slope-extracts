"""Builds one cell's three layer files and its entry.

    python -m slope_extracts.build_cell <cell-id> --out <dir> [--dem <GeoTIFF> ...]

Writes <dir>/<cell>/{t0-3m,t0-2m,t1-4}.json.gz, <dir>/<cell>/tile.img (see tile.py) and
<dir>/<cell>/entry.json; a layer with no polygon has no file, its entry EMPTY. When any of those files
would be over the deploy job's limits, the cell is split instead: <dir>/<cell>/<quarter>/<layer>.json.gz
for its four 0.125-degree quarters, each the cell's polygons clipped to the quarter. A quarter's t0-2m
still over a limit is left out (no file; its entry is LEFT_OUT); a quarter's other layer over one fails
the cell, and a failed cell leaves no folder. With --dem, the given
files are the only elevation source (tests and local runs); without it the cell reads its area's source
(sources.py): USGS 3DEP lidar and the ~10 m DEM where lidar has a gap, or NRCan's HRDEM lidar and
MRDEM-30 where lidar has a gap. An hrdem cell with no lidar pixel leaves out its t0-2m (LEFT_OUT, no file):
from 30 m elevation its 2 m bands would only repeat t0-3m's.

A cell is built from its id alone, with no region, so the same entry point can build a cell asked for
on demand later.
"""
import argparse
import copy
import datetime
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from rasterio import Affine
from rasterio.enums import Resampling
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
    return classes.polygons(cls, transform, crs, cell_id, p['edges'], p['keep'], p['simplify'], p['min_area'],
                            block_m=p.get('block_m'))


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
            # NRCan's lidar, then MRDEM-30 where it has a gap. The mosaic search must answer, and with no
            # project the Vancouver probe too, before a cell is built without lidar; then no mosaic tile is read.
            lidar = sources.hrdem_tiles(lb[1], lb[0], lb[3], lb[2])
            projects = sources.hrdem_projects(lb[1], lb[0], lb[3], lb[2])
            if not projects:
                sources.hrdem_probe()
                log(f'{cell_id}: no NRCan lidar project meets the frame: built from MRDEM-30 alone')
                lidar = []
            fallback = [sources.MRDEM_DTM]
        else:
            tiles = sources.lidar_tiles(lb[1], lb[0], lb[3], lb[2])
            lidar = [t['url'] for t in tiles]
            projects = sorted({t['project'] for t in tiles})
            fallback = sources.dem10m_tiles(lb[1], lb[0], lb[3], lb[2])
        log(f'{cell_id}: {len(lidar)} lidar tile(s) from {", ".join(projects) or "no project"}')

    if source == 'hrdem':
        # MRDEM-30 is read whatever answers: one that can't be read fails the cell rather than leave its gaps empty
        z2, t2, crs, fr, n_lidar = dem.elevation_2m(
            cell_id, lidar, fallback, exists=None, fill_resampling=Resampling.cubic,
            fill_env={'GDAL_HTTP_TIMEOUT': str(sources.MRDEM_TIMEOUT_S)})
        fractions = {'lidar': fr['lidar'], 'dem10m': 0, 'dem30m': fr['fill'], 'none': fr['none']}
    else:
        exists = None if dem_paths else _http_exists
        z2, t2, crs, fr, n_lidar = dem.elevation_2m(cell_id, lidar, fallback, exists=exists)
        fractions = {'lidar': fr['lidar'], 'dem10m': fr['fill'], 'none': fr['none']}
    log(f'{cell_id}: 2 m mosaic {z2.shape}, lidar {fr["lidar"]:.1%}, {"MRDEM-30" if source == "hrdem" else "10 m"} '
        f'{fr["fill"]:.1%}, none {fr["none"]:.1%}')
    # "An hrdem cell with no lidar leaves out its 2 m layer"
    skip_2m = source == 'hrdem' and n_lidar == 0

    cliffs = _layer_bands(z2, t2, crs, cell_id, recipe.TIER0_CLIFFS)
    bands2 = None if skip_2m else _layer_bands(z2, t2, crs, cell_id, recipe.TIER0_BANDS_2M)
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
        't0-2m': None if skip_2m else {0: {**bands2, **cliffs}},
        't1-4': low,
    }
    cell_dir = os.path.join(out_dir, cell_id)
    os.makedirs(cell_dir, exist_ok=True)
    try:
        encoded = {name: _encode(cellfile.build(cell_id, name, t)) for name, t in tiers.items() if t is not None}
        over = {name: e[2] for name, e in encoded.items() if e[2]}
        if over:
            del encoded  # nothing whole-cell reaches the disk
            log(f'::warning::cell {cell_id}: written as four quarters: ' +
                '; '.join(f'{n} is {" and ".join(o)}' for n, o in over.items()))
            body = {'quarters': _write_quarters(cell_id, cell_dir, tiers, log)}
        else:
            body = {'layers': _write_whole(cell_dir, encoded, skip_2m)}
            del encoded
        built = (today or datetime.date.today()).isoformat()
        entry = {
            'cell': cell_id,
            'recipe': recipe.current(source),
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


def _write_whole(cell_dir, encoded, skip_2m=False):
    """Each layer's file, {layer: entry}, in recipe.LAYERS order; with skip_2m, t0-2m left out where
    t0-3m holds a polygon, else empty."""
    layers = {}
    for name in recipe.LAYERS:
        if name not in encoded:  # t0-2m with skip_2m: decided once t0-3m is known
            continue
        raw, data, _over = encoded[name]
        stats = cellfile.stats(json.loads(raw))
        if _empty(stats):
            layers[name] = copy.deepcopy(EMPTY)
            continue
        with open(os.path.join(cell_dir, f'{name}.json.gz'), 'wb') as fh:
            fh.write(data)
        layers[name] = {'bytes': len(data), 'tiers': stats}
    if skip_2m:
        layers[OPTIONAL_LAYER] = copy.deepcopy(LEFT_OUT if layers['t0-3m']['bytes'] else EMPTY)
    return {name: layers[name] for name in recipe.LAYERS}


def _write_quarters(cell_id, cell_dir, tiers, log):
    """Each layer's polygons clipped to the four quarters, written per quarter; {quarter: {"layers": ...}}."""
    qs = grid.quarters(cell_id)
    out = {q: {'layers': {}} for q in qs}
    for q in qs:
        os.makedirs(os.path.join(cell_dir, q))
    for name in recipe.LAYERS:
        if tiers[name] is None:  # t0-2m of an hrdem cell with no lidar: after t0-3m, below
            continue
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
    if tiers[OPTIONAL_LAYER] is None:
        for q in qs:
            ls = out[q]['layers']
            ls[OPTIONAL_LAYER] = copy.deepcopy(LEFT_OUT if ls['t0-3m']['bytes'] else EMPTY)
            out[q]['layers'] = {name: ls[name] for name in recipe.LAYERS}
    return out


def _http_exists(url):
    import urllib.request
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': sources.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


# A cell still building after this long is ended, with every process it started ("A cell's build ends
# after 60 minutes"): about 2.7 times the slowest healthy cell seen (22 minutes); three fit in a job.
CELL_SECONDS = 3600


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cells', nargs='*')
    ap.add_argument('--out', required=True)
    ap.add_argument('--dem', action='append')
    ap.add_argument('--areas', default='areas.json')
    # the child's entry: build this one cell, with the job's state file
    ap.add_argument('--one')
    ap.add_argument('--state')
    args = ap.parse_args(argv)
    if (args.one is None) == (not args.cells):
        ap.error('give the cells to build, or --one <cell>')
    if args.one is not None and not args.state:
        ap.error('--one needs --state')
    return args


def _load_state(path):
    """The job state file: what a job's cells share. One that can't be read records nothing."""
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def with_job_state(path, fn):
    """Runs fn() with the job's shared state ("A build job stops asking a catalogue that failed it"): a
    catalogue that went unanswered in an earlier cell's process stays unasked, and one that goes
    unanswered now is written for the next. Written whole to a temporary name, then renamed."""
    down = _load_state(path).get('catalogue_down')
    if isinstance(down, str):
        sources._CATALOGUE_DOWN = down
    try:
        return fn()
    finally:
        if sources._CATALOGUE_DOWN is not None:
            tmp = f'{path}.{os.getpid()}.tmp'
            with open(tmp, 'w') as fh:
                json.dump({'catalogue_down': str(sources._CATALOGUE_DOWN)}, fh)
            os.replace(tmp, path)


def child_command(cell, args, state):
    """The command that builds one cell in a process of its own, its output unbuffered."""
    cmd = [sys.executable, '-u', '-m', 'slope_extracts.build_cell', '--one', cell, '--out', args.out,
           '--areas', args.areas, '--state', state]
    for d in args.dem or []:
        cmd += ['--dem', d]
    return cmd


def _limit(seconds):
    return f'{seconds // 60} minutes' if seconds >= 60 else f'{seconds} seconds'


def run_child(cell, args, state, seconds=CELL_SECONDS, command=child_command):
    """(built, why) for one cell built by a child process in a session of its own: past `seconds` the
    whole session (the child and what it started, mkgmap included) is killed. `why` is None when the
    child printed its own error."""
    proc = subprocess.Popen(command(cell, args, state), stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        rc = proc.wait(timeout=seconds)
        why = None
    except subprocess.TimeoutExpired:
        rc, why = None, f'its build ran over {_limit(seconds)} and was ended'
    # whatever the child left running goes too, before the next cell starts
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()
    if why:
        return False, why
    if rc < 0:
        return False, f'its process was ended by signal {-rc}'
    return rc == 0, None


def _one(cell, args, cell_source, state):
    with_job_state(state, lambda: build(cell, args.out, args.dem, source=cell_source[cell]))


def run_inline(cell, args, state):
    """run_child's stand-in for tests: the cell built in this process, its module state reset as a new
    process would have it."""
    sources._CATALOGUE_DOWN = None
    sources._PROBED = False
    try:
        _one(cell, args, site.cell_sources(site.load_areas(args.areas)), state)
    except Exception as e:
        print(f'::error::cell {cell} failed: {e}', file=sys.stderr)
        return False, None
    return True, None


def main(argv=None, run_cell=None):
    """Cells are given as plain ids, as the workflow's plan lists them; the list as given is written to
    <out>/jobs.txt, which the deploy job checks the artifact against. Each cell is built in a process of
    its own (run_child); with --one, this process is that child."""
    args = parse_args(argv)
    try:
        cell_source = site.cell_sources(site.load_areas(args.areas))
    except (OSError, ValueError) as e:
        print(f'::error::the areas list is not valid: {e}', file=sys.stderr)
        return 1
    if args.one is not None:
        try:
            if args.one not in cell_source:
                raise ValueError(f'no area covers cell {args.one}')
            _one(args.one, args, cell_source, args.state)
        except Exception as e:  # the parent removes any partial folder
            print(f'::error::cell {args.one} failed: {e}', file=sys.stderr)
            return 1
        return 0
    run_cell = run_cell or run_child
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'jobs.txt'), 'w') as fh:
        fh.write(' '.join(args.cells) + '\n')
    failed = []
    # the job state file lives outside --out: the artifact holds only jobs.txt, failed.json and cells
    with tempfile.TemporaryDirectory(prefix='slope-job-') as state_dir:
        state = os.path.join(state_dir, 'state.json')
        for c in args.cells:
            if c not in cell_source:
                print(f'::error::cell {c} failed: no area covers cell {c}', file=sys.stderr)
                failed.append(c)
                continue
            ok, why = run_cell(c, args, state)
            if not ok:
                # a failed cell leaves no folder, however its process ended
                shutil.rmtree(os.path.join(args.out, c), ignore_errors=True)
                if why:
                    print(f'::error::cell {c} failed: {why}', file=sys.stderr)
                failed.append(c)
    if failed:
        with open(os.path.join(args.out, 'failed.json'), 'w') as fh:
            json.dump(failed, fh)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
