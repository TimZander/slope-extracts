"""A cell's compiled tile: its `t0-3m` and `t1-4` polygons as a Garmin IMG map tile, `cells/<cell>/tile.img`.

The build job writes the tile's Polish (.mp) source from the cell's layer files and compiles it with the
vendored mkgmap (tools/mkgmap/, every jar's SHA-256 checked before each compile) on the runner's Java.
The tile is a transparent, unlabelled polygon map, one zoom level per tier, each class on the type code
the reader's watch styling uses; it holds no colour. `t0-2m` is never in a tile.

Standard library only (the plan job imports TILE_VERSION from here).
"""
import datetime
import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile

from . import cellfile, grid

# Bump when a tile's form changes (its Polish source, its options, mkgmap): the plan then builds every
# cell with polygons again for its tile, without a recipe bump that would claim the geometry changed.
TILE_VERSION = 1
FILE_NAME = 'tile.img'
# The deploy job's limit per file; a larger tile is left out.
MAX_TILE_BYTES = 20 * 1024 * 1024
# A compile running longer is ended and its cell fails (the spike's longest took 9 s).
COMPILE_SECONDS = 600
# The spike's compiles peaked near 1 GB; the 16 GB runner also holds the build's own Python process.
HEAP = '-Xmx6g'

MKGMAP_DIR = pathlib.Path(__file__).resolve().parent.parent / 'tools' / 'mkgmap'
JARS = {
    'mkgmap.jar': '2c7323dd82c599a732224e3b761c7b7ac3c19a0a0f4fe6f4eaafc575c72c0837',
    'lib/fastutil-6.5.15-mkg.1b.jar': '0c750f3a0cff8d5c533d73795211ee5b7f828948f01769617f3c997833a80835',
    'lib/osmpbf-1.3.3.jar': 'a329c9498c62fab7b23f6400c073e53f37d8b482101bc33918bf78ca27be647d',
    'lib/protobuf-java-2.5.0.jar': 'e0c1c64575c005601725e7c6a02cebf9e1285e888f756b2a1d73ffa8d725cc74',
}

# (tier, class) -> type code. Tier 0's `40` and `55` are recipe 1's classes (35-45 and the cliffs).
TYPE_CODES = {
    ('0', '27'): '0x10F06', ('0', '30'): '0x10F10', ('0', '32'): '0x10F01', ('0', '35'): '0x10F02',
    ('0', '40'): '0x10F02', ('0', '45'): '0x10F03', ('0', '50'): '0x10F04', ('0', '55'): '0x10F05',
    ('0', '60'): '0x10F05',
    ('1', '35'): '0x10F07', ('1', '40'): '0x10F08', ('1', '45'): '0x10F09', ('1', '55'): '0x10F0A',
    ('2', '35'): '0x10F0C', ('2', '40'): '0x10F0D', ('2', '45'): '0x10F0E',
    ('3', '35'): '0x10F0C', ('3', '40'): '0x10F0D', ('3', '45'): '0x10F0E',
    ('4', '30'): '0x10F0F',
}
# Bits per level: level n is tier n's; level 5 is empty, as mkgmap wants its top level.
LEVEL_BITS = (24, 23, 22, 21, 20, 19)
TILE_LAYERS = ('t0-3m', 't1-4')
# The line mkgmap prints first on stderr: a failure after it is mkgmap's own (the tile is left out); one
# before it is the runner's (the JVM never started mkgmap) and fails the cell.
BANNER = b'Mkgmap version'


def map_number(cell):
    """`7`, the row + 360 in three digits, the column + 720 in four: unique per cell, eight digits."""
    row, col = grid.parse_cell(cell)
    return f'7{row + 360:03d}{col + 720:04d}'


def product_version(built):
    """The Map Version a watch shows: the ISO week-year's last two digits x 100 + the ISO week."""
    year, week, _ = datetime.date.fromisoformat(built).isocalendar()
    return (year % 100) * 100 + week


def mkgmap_args(cell, built, out_dir, mp_path):
    return [
        f'--output-dir={out_dir}', f'--mapname={map_number(cell)}', f'--description=Slope {cell}',
        '--family-id=65300', '--product-id=1', '--series-name=slope-shading', '--family-name=Custom Maps',
        '--draw-priority=31', '--add-pois-to-areas', '--index', '--remove-short-arcs', '--code-page=1252',
        f'--product-version={product_version(built)}', str(mp_path),
    ]


def _degrees(units):
    return f'{units * 360 / 2 ** 24:.6f}'


def ring_line(tier, flat):
    """One `Data<tier>=` line of a ring stored as cellfile's flat differences."""
    pts = cellfile.decode_ring(flat)
    return f'Data{tier}=' + ','.join(f'({_degrees(y)},{_degrees(x)})' for y, x in pts)


def polish_text(cell, docs):
    """The tile's Polish source, in chunks: the header, then each document's polygons in its order."""
    yield '\n'.join([
        '[IMG ID]', f'ID={map_number(cell)}', f'Name=Slope {cell}', 'Transparent=Y', 'Routing=N',
        'Codepage=1252', f'Levels={len(LEVEL_BITS)}',
        *(f'Level{i}={b}' for i, b in enumerate(LEVEL_BITS)),
        *(f'Zoom{i}={i}' for i in range(len(LEVEL_BITS))),
        '[END-IMG ID]', '', ''])
    for doc in docs:
        for t, classes in doc['tiers'].items():
            for b, polys in classes.items():
                code = TYPE_CODES.get((t, b))
                if code is None:
                    raise ValueError(f'cell {cell}: no type code for tier {t} class {b}')
                for poly in polys:
                    yield '\n'.join(['[POLYGON]', f'Type={code}', f'EndLevel={t}',
                                     *(ring_line(t, r) for r in poly), '[END]', '', ''])


def source_files(cell_dir, entry):
    """The layer files a cell's tile is compiled from, in order: all of `t0-3m`, then all of `t1-4`;
    within a layer a split cell's quarters by qrow then qcol. Layers with no file are skipped."""
    cell_dir = pathlib.Path(cell_dir)
    out = []
    for layer in TILE_LAYERS:
        if 'quarters' in entry:
            for q, qe in entry['quarters'].items():
                if qe['layers'][layer]['bytes'] > 0:
                    out.append(cell_dir / q / f'{layer}.json.gz')
        elif entry['layers'][layer]['bytes'] > 0:
            out.append(cell_dir / f'{layer}.json.gz')
    return out


def check_jars(mkgmap_dir=MKGMAP_DIR):
    """Every vendored jar is the pinned file, else RuntimeError naming it."""
    for rel, want in JARS.items():
        p = pathlib.Path(mkgmap_dir) / rel
        try:
            got = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError as e:
            raise RuntimeError(f'the vendored {rel} could not be read: {e}')
        if got != want:
            raise RuntimeError(f'the vendored {rel} is not the pinned file (sha256 {got}, pinned {want})')


def compile_tile(cell, built, docs, dest, log=print, java=None, mkgmap_dir=MKGMAP_DIR, run=subprocess.run):
    """Writes the cell's tile to `dest` and returns its size, or returns 0 with a warning when mkgmap
    rejects the cell or the tile is over MAX_TILE_BYTES (the cell is then published without one).

    Raises RuntimeError, failing the cell, when a jar isn't its pin, Java can't run, the JVM exits before
    mkgmap starts (no BANNER), the run is ended by a signal, or it runs over COMPILE_SECONDS: none of
    those is the cell's own doing, so its tile must be tried again."""
    check_jars(mkgmap_dir)
    java = java or os.environ.get('SLOPE_JAVA') or 'java'
    with tempfile.TemporaryDirectory(prefix=f'tile-{cell}-') as work:
        mp = pathlib.Path(work) / 'tile.mp'
        with open(mp, 'w', encoding='ascii') as fh:
            for chunk in polish_text(cell, docs):
                fh.write(chunk)
        out_dir = pathlib.Path(work) / 'out'
        out_dir.mkdir()
        cmd = [java, HEAP, '-jar', str(pathlib.Path(mkgmap_dir) / 'mkgmap.jar'), *mkgmap_args(cell, built, out_dir, mp)]
        try:
            done = run(cmd, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=COMPILE_SECONDS)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'cell {cell}: mkgmap ran over {COMPILE_SECONDS // 60} minutes and was ended')
        except OSError as e:
            raise RuntimeError(f'cell {cell}: Java could not run mkgmap ({java}): {e}')
        err = done.stderr or b''
        if done.returncode < 0:
            raise RuntimeError(f'cell {cell}: mkgmap was ended by signal {-done.returncode}')
        if done.returncode > 0 and BANNER not in err:
            raise RuntimeError(f'cell {cell}: Java exited with {done.returncode} before mkgmap started: '
                               + err[-400:].decode('utf-8', 'replace').replace('\n', ' ').strip())
        img = out_dir / f'{map_number(cell)}.img'
        if done.returncode != 0 or not img.is_file():
            tail = err[-400:].decode('utf-8', 'replace').replace('\n', ' ').strip()
            why = f'mkgmap exited with {done.returncode}' if done.returncode else 'mkgmap wrote no tile'
            log(f'::warning::cell {cell}: published without its compiled tile: {why}: {tail}')
            return 0
        size = img.stat().st_size
        if size > MAX_TILE_BYTES:
            log(f'::warning::cell {cell}: published without its compiled tile: {size} bytes, over the '
                f'{MAX_TILE_BYTES}-byte limit per file')
            return 0
        shutil.move(str(img), str(dest))
        return size
