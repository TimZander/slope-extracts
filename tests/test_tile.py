"""A cell's compiled tile (change prebuilt-cell-tiles): the Polish writer, the mkgmap call, the vendored
jars, and the build job writing `tile.img` and the entry's `tile`."""
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess

import pytest

from slope_extracts import build_cell, cellfile, grid, tile

ROOT = pathlib.Path(__file__).resolve().parent.parent
HAS_JAVA = shutil.which('java') is not None


def ring(cell, dy=0, dx=0, size=50):
    s, w, _n, _e = grid.cell_bounds(cell)
    y, x = grid.to_units(s) + 1000 + dy, grid.to_units(w) + 1000 + dx
    return [(y, x), (y + size, x), (y + size, x + size)]


def doc(cell, layer, tiers, quarter=None):
    return cellfile.build(cell, layer, tiers, quarter=quarter)


def polish(cell, docs):
    return ''.join(tile.polish_text(cell, docs))


def blocks(text):
    return [b for b in text.split('[POLYGON]\n')[1:]]


# --- Requirement: A tile is compiled with fixed options -------------------------------------------

@pytest.mark.parametrize('cell, number', [('158_-425', '75180295'), ('-360_-720', '70000000'), ('359_719', '77191439')])
def test_a_cells_map_number(cell, number):
    assert tile.map_number(cell) == number


@pytest.mark.parametrize('built, version', [('2026-12-05', 2649), ('2027-01-01', 2653), ('2025-12-29', 2601)])
def test_the_map_version_is_the_built_dates_iso_week(built, version):
    # "The Map Version" and "The Map Version at New Year": the ISO week-year's last two digits
    assert tile.product_version(built) == version


def test_the_mkgmap_options(tmp_path):
    args = tile.mkgmap_args('158_-425', '2026-12-05', tmp_path / 'out', tmp_path / 'tile.mp')
    assert args == [
        f'--output-dir={tmp_path / "out"}', '--mapname=75180295', '--description=Slope 158_-425',
        '--family-id=65300', '--product-id=1', '--series-name=slope-shading', '--family-name=Custom Maps',
        '--draw-priority=31', '--add-pois-to-areas', '--index', '--remove-short-arcs', '--code-page=1252',
        '--product-version=2649', str(tmp_path / 'tile.mp')]
    assert not any(a.startswith('--gmapsupp') or a.endswith('.typ') or a.startswith('--area-name') for a in args)


# --- Requirement: A tile draws each tier at its own level -----------------------------------------

def test_the_polish_header():
    text = polish('158_-425', [])
    head = text.split('[END-IMG ID]')[0].splitlines()
    for line in ('[IMG ID]', 'ID=75180295', 'Name=Slope 158_-425', 'Transparent=Y', 'Routing=N', 'Codepage=1252',
                 'Levels=6', 'Level0=24', 'Level1=23', 'Level2=22', 'Level3=21', 'Level4=20', 'Level5=19',
                 'Zoom0=0', 'Zoom5=5'):
        assert line in head


def test_a_tier_1_polygon_with_a_hole():
    c = '158_-425'
    poly = [ring(c, size=400), ring(c, 100, 100, 50)]
    text = polish(c, [doc(c, 't1-4', {1: {40: [poly]}})])
    (b,) = blocks(text)
    lines = b.splitlines()
    assert lines[0] == 'Type=0x10F08' and lines[1] == 'EndLevel=1'
    data = [l for l in lines if l.startswith('Data')]
    assert len(data) == 2 and all(l.startswith('Data1=') for l in data)
    y, x = poly[0][0]
    assert data[0].startswith(f'Data1=({y * 360 / 2 ** 24:.6f},')  # outer first
    assert 'Label' not in text


def test_a_point_in_degrees():
    pts = [(1_864_135, -4_939_958), (1_864_145, -4_939_958), (1_864_145, -4_939_948)]
    assert tile.ring_line(0, cellfile.encode_ring(pts)).startswith('Data0=(39.999998,-105.999999),')


# --- Requirement: A tile's polygons carry their class's type code ----------------------------------

TABLE = {('0', '27'): '0x10F06', ('0', '30'): '0x10F10', ('0', '32'): '0x10F01', ('0', '35'): '0x10F02',
         ('0', '40'): '0x10F02', ('0', '45'): '0x10F03', ('0', '50'): '0x10F04', ('0', '55'): '0x10F05',
         ('0', '60'): '0x10F05', ('1', '35'): '0x10F07', ('1', '40'): '0x10F08', ('1', '45'): '0x10F09',
         ('1', '55'): '0x10F0A', ('2', '35'): '0x10F0C', ('2', '40'): '0x10F0D', ('2', '45'): '0x10F0E',
         ('3', '35'): '0x10F0C', ('3', '40'): '0x10F0D', ('3', '45'): '0x10F0E', ('4', '30'): '0x10F0F'}


def test_the_type_code_table():
    assert tile.TYPE_CODES == TABLE


def test_a_cliff_in_tier_0():
    c = '158_-425'
    (b,) = blocks(polish(c, [doc(c, 't0-3m', {0: {60: [[ring(c)]]}})]))
    assert b.splitlines()[:2] == ['Type=0x10F05', 'EndLevel=0']


def test_a_class_the_table_doesnt_give():
    c = '158_-425'
    with pytest.raises(ValueError, match='tier 2 class 30'):
        polish(c, [doc(c, 't1-4', {2: {30: [[ring(c)]]}})])


# --- Requirement: A cell with polygons has a compiled tile (its polygons' order) -------------------

def test_polygons_keep_the_files_order():
    c = '158_-425'
    t03 = doc(c, 't0-3m', {0: {27: [[ring(c, 0)]], 60: [[ring(c, 1)]]}})
    low = doc(c, 't1-4', {1: {35: [[ring(c, 2)]]}, 4: {30: [[ring(c, 3)]]}})
    types = [b.splitlines()[0] for b in blocks(polish(c, [t03, low]))]
    assert types == ['Type=0x10F06', 'Type=0x10F05', 'Type=0x10F07', 'Type=0x10F0F']


def test_a_split_cells_files_go_in_layer_then_quarter_order(tmp_path):
    c = '158_-425'
    qs = grid.quarters(c)
    entry = {'quarters': {q: {'layers': {l: {'bytes': 0 if (q == qs[1] and l == 't1-4') else 5, 'tiers': {}}
                                          for l in ('t0-3m', 't0-2m', 't1-4')}} for q in qs}}
    got = [p.relative_to(tmp_path).as_posix() for p in tile.source_files(tmp_path, entry)]
    assert got == [f'{q}/t0-3m.json.gz' for q in qs] + [f'{q}/t1-4.json.gz' for q in qs if q != qs[1]]


def test_a_whole_cells_files_leave_out_t0_2m(tmp_path):
    entry = {'layers': {l: {'bytes': 5, 'tiers': {}} for l in ('t0-3m', 't0-2m', 't1-4')}}
    assert [p.name for p in tile.source_files(tmp_path, entry)] == ['t0-3m.json.gz', 't1-4.json.gz']


# --- Requirement: mkgmap is vendored and checked before every compile -----------------------------

def test_the_pins_are_the_vendored_jars():
    for rel, want in tile.JARS.items():
        assert hashlib.sha256((tile.MKGMAP_DIR / rel).read_bytes()).hexdigest() == want
    assert tile.JARS['mkgmap.jar'] == '2c7323dd82c599a732224e3b761c7b7ac3c19a0a0f4fe6f4eaafc575c72c0837'
    assert set(tile.JARS) == {'mkgmap.jar', 'lib/fastutil-6.5.15-mkg.1b.jar', 'lib/osmpbf-1.3.3.jar',
                              'lib/protobuf-java-2.5.0.jar'}


def test_where_the_source_is():
    notice = (tile.MKGMAP_DIR / 'NOTICE').read_text()
    for name in ('4923', 'svn.mkgmap.org.uk/mkgmap/trunk', 'v1.3.3', 'protobuf-java 2.5.0', 'fastutil 6.5.15'):
        assert name in notice
    for licence in ('LICENSE-mkgmap.txt', 'LICENSE-fastutil.txt', 'LICENSE-osmpbf.txt', 'LICENSE-protobuf.txt'):
        assert (tile.MKGMAP_DIR / licence).stat().st_size > 500


@pytest.fixture
def changed_jars(tmp_path):
    root = tmp_path / 'mkgmap'
    shutil.copytree(tile.MKGMAP_DIR, root)
    p = root / 'lib' / 'osmpbf-1.3.3.jar'
    data = bytearray(p.read_bytes())
    data[100] ^= 1
    p.write_bytes(bytes(data))
    return root


def test_a_changed_jar_compiles_nothing(tmp_path, changed_jars):
    c = '158_-425'
    calls = []
    with pytest.raises(RuntimeError, match='osmpbf-1.3.3.jar'):
        tile.compile_tile(c, '2026-12-05', [doc(c, 't0-3m', {0: {30: [[ring(c)]]}})], tmp_path / 'tile.img',
                          mkgmap_dir=changed_jars, run=lambda *a, **k: calls.append(a))
    assert calls == [] and not (tmp_path / 'tile.img').exists()


# --- Requirements: A compiled tile that fails or is too large is left out; A compile that hangs ----

BANNER = b'Mkgmap version 4923\nTime started: ...\n'


def fake_run(write=None, returncode=0, raise_=None, stderr=BANNER + b'SEVERE: something'):
    """A stand-in for subprocess.run of mkgmap: writes `write` bytes as the tile; mkgmap's own output on
    stderr starts with its version line."""
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        if raise_:
            raise raise_
        out = next(a.split('=', 1)[1] for a in cmd if a.startswith('--output-dir='))
        name = next(a.split('=', 1)[1] for a in cmd if a.startswith('--mapname='))
        if write is not None:
            pathlib.Path(out, f'{name}.img').write_bytes(write)
        return subprocess.CompletedProcess(cmd, returncode, b'', stderr)
    run.seen = seen
    return run


def compile_with(tmp_path, run, logs):
    c = '158_-425'
    return tile.compile_tile(c, '2026-12-05', [doc(c, 't0-3m', {0: {30: [[ring(c)]]}})], tmp_path / 'tile.img',
                             run=run, log=logs.append, java='java')


def test_the_compile_runs_bounded_with_its_heap(tmp_path):
    run = fake_run(write=b'x' * 600)
    assert compile_with(tmp_path, run, []) == 600
    cmd = run.seen['cmd']
    assert cmd[:4] == ['java', '-Xmx6g', '-jar', str(tile.MKGMAP_DIR / 'mkgmap.jar')]
    assert run.seen['timeout'] == 600
    assert (tmp_path / 'tile.img').read_bytes() == b'x' * 600


# Requirement: A compile the runner fails fails its cell ("The JVM doesn't start mkgmap", "Killed for memory")
def test_the_jvm_doesnt_start_mkgmap(tmp_path):
    err = b'Error occurred during initialization of VM\nCould not reserve enough space for object heap\n'
    with pytest.raises(RuntimeError, match='before mkgmap started'):
        compile_with(tmp_path, fake_run(returncode=1, stderr=err), [])


def test_killed_for_memory(tmp_path):
    with pytest.raises(RuntimeError, match='signal 9'):
        compile_with(tmp_path, fake_run(returncode=-9), [])


def test_no_java_at_the_given_path(tmp_path):
    with pytest.raises(RuntimeError, match='Java'):
        c = '158_-425'
        tile.compile_tile(c, '2026-12-05', [doc(c, 't0-3m', {0: {30: [[ring(c)]]}})], tmp_path / 'tile.img',
                          java=str(tmp_path / 'no-java'), log=lambda *_: None)


def test_mkgmap_fails(tmp_path):
    logs = []
    assert compile_with(tmp_path, fake_run(returncode=1), logs) == 0
    assert not (tmp_path / 'tile.img').exists()
    assert any(l.startswith('::warning::') and '158_-425' in l for l in logs)


def test_no_tile_written(tmp_path):
    logs = []
    assert compile_with(tmp_path, fake_run(returncode=0), logs) == 0
    assert not (tmp_path / 'tile.img').exists()
    assert any(l.startswith('::warning::') and '158_-425' in l for l in logs)


def test_a_tile_too_large(tmp_path):
    logs = []
    assert compile_with(tmp_path, fake_run(write=b'x' * (tile.MAX_TILE_BYTES + 1)), logs) == 0
    assert not (tmp_path / 'tile.img').exists()
    assert any(l.startswith('::warning::') and '158_-425' in l for l in logs)


def test_a_tile_exactly_at_the_limit_is_kept(tmp_path):
    assert compile_with(tmp_path, fake_run(write=b'x' * tile.MAX_TILE_BYTES), []) == tile.MAX_TILE_BYTES


def test_a_compile_that_hangs(tmp_path):
    with pytest.raises(RuntimeError, match='10 minutes'):
        compile_with(tmp_path, fake_run(raise_=subprocess.TimeoutExpired('java', 600)), [])


def test_no_java_fails_the_cell_rather_than_leaving_its_tile_out(tmp_path):
    # a missing Java is the runner's fault, not the cell's: left out, the tile would never be built again
    with pytest.raises(RuntimeError, match='Java'):
        compile_with(tmp_path, fake_run(raise_=FileNotFoundError('java')), [])


@pytest.mark.skipif(not HAS_JAVA, reason='Java is not installed')
def test_a_real_compile(tmp_path):
    c = '158_-425'
    poly = [ring(c, size=4000), ring(c, 1000, 1000, 500)]
    docs = [doc(c, 't0-3m', {0: {30: [poly], 60: [[ring(c, 5000, 5000, 300)]]}}),
            doc(c, 't1-4', {1: {40: [poly]}, 4: {30: [poly]}})]
    size = tile.compile_tile(c, '2026-12-05', docs, tmp_path / 'tile.img', log=lambda *_: None)
    data = (tmp_path / 'tile.img').read_bytes()
    assert size == len(data) > 0 and data[0x10:0x16] == b'DSKIMG'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['tile.img']  # nothing else of mkgmap's is left


# --- the build job: Requirement: A cell with polygons has a compiled tile; A cell's entry gives its compiled tile

def test_a_whole_cells_tile(mini_cell, cone_dem, tmp_path, monkeypatch):
    seen = []
    real = tile.polish_text
    monkeypatch.setattr(tile, 'polish_text', lambda cell, docs: real(cell, [seen.append(d['layer']) or d for d in docs]))
    monkeypatch.setattr(tile, 'compile_tile', fake_compile(monkeypatch))
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    cdir = tmp_path / 'out' / mini_cell
    assert sorted(p.name for p in cdir.iterdir()) == ['entry.json', 't0-2m.json.gz', 't0-3m.json.gz', 't1-4.json.gz', 'tile.img']
    assert seen == ['t0-3m', 't1-4']
    assert entry['tile'] == {'bytes': (cdir / 'tile.img').stat().st_size, 'version': tile.TILE_VERSION}
    assert json.loads((cdir / 'entry.json').read_text())['tile'] == entry['tile']


def fake_compile(monkeypatch, size=777):
    """compile_tile without Java: runs the Polish writer over the docs, then writes `size` bytes (0: none)."""
    def compile_tile(cell, built, docs, dest, log=print, **kw):
        assert '[IMG ID]' in ''.join(tile.polish_text(cell, docs))
        if not size:
            return 0
        pathlib.Path(dest).write_bytes(bytes(16) + b'DSKIMG' + bytes(size - 22))
        return size
    return compile_tile


def test_a_split_cells_one_tile(mini_cell, cone_dem, tmp_path, monkeypatch):
    from test_core import _pad_gzip, _whole
    _pad_gzip(monkeypatch, 't0-2m', build_cell.MAX_FILE_BYTES, where=_whole)
    monkeypatch.setattr(tile, 'compile_tile', fake_compile(monkeypatch))
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    cdir = tmp_path / 'out' / mini_cell
    assert 'quarters' in entry and entry['tile'] == {'bytes': 777, 'version': tile.TILE_VERSION}
    assert sorted(p.name for p in cdir.iterdir()) == sorted(['entry.json', 'tile.img', *grid.quarters(mini_cell)])
    assert not list(cdir.glob('*/tile.img'))


def test_a_flat_cell_has_no_tile(mini_cell, tmp_path, monkeypatch):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds
    from conftest import CRS, MINI
    s, w, n, e = MINI
    left, bottom, right, top = transform_bounds('EPSG:4326', CRS, w, s, e, n, densify_pts=21)
    left, bottom, right, top = left - 400, bottom - 400, right + 400, top + 400
    width, height = int(right - left), int(top - bottom)
    path = tmp_path / 'flat.tif'
    with rasterio.open(path, 'w', driver='GTiff', width=width, height=height, count=1, dtype='float32', crs=CRS,
                       transform=from_origin(left, top, 1.0, 1.0), nodata=np.nan) as dst:
        dst.write(np.full((height, width), 1500.0, dtype='float32'), 1)
    calls = []
    monkeypatch.setattr(tile, 'compile_tile', lambda *a, **k: calls.append(a))
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), [str(path)], log=lambda *_: None)
    assert entry['tile'] == {'bytes': 0, 'version': tile.TILE_VERSION} and calls == []
    assert sorted(p.name for p in (tmp_path / 'out' / mini_cell).iterdir()) == ['entry.json']


def test_an_hrdem_cell_of_no_elevation_has_no_tile(mini_cell, tmp_path, monkeypatch):
    """An hrdem cell no lidar project meets and MRDEM-30 has no value over (sea): no polygon, no tile."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from slope_extracts import sources
    path = tmp_path / 'sea.tif'
    with rasterio.open(path, 'w', driver='GTiff', width=200, height=200, count=1, dtype='float32', crs='EPSG:26913',
                       transform=from_origin(390000, 4390000, 30.0, 30.0), nodata=-32767.0) as dst:
        dst.write(np.full((200, 200), -32767.0, dtype='float32'), 1)
    monkeypatch.setattr(sources, 'MRDEM_DTM', str(path))
    monkeypatch.setattr(sources, 'hrdem_tiles', lambda *a, **k: ['x'])
    monkeypatch.setattr(sources, 'hrdem_projects', lambda *a, **k: [])
    monkeypatch.setattr(sources, 'hrdem_probe', lambda **k: None)
    calls = []
    monkeypatch.setattr(tile, 'compile_tile', lambda *a, **k: calls.append(a))
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), source='hrdem', log=lambda *_: None)
    assert entry['tile'] == {'bytes': 0, 'version': tile.TILE_VERSION} and calls == []


def test_a_rejected_tile_publishes_the_cell_without_it(mini_cell, cone_dem, tmp_path, monkeypatch):
    monkeypatch.setattr(tile, 'compile_tile', fake_compile(monkeypatch, size=0))
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    cdir = tmp_path / 'out' / mini_cell
    assert entry['tile'] == {'bytes': 0, 'version': tile.TILE_VERSION}
    assert 'tile.img' not in [p.name for p in cdir.iterdir()] and (cdir / 't0-3m.json.gz').exists()


# Requirement: A tile's polygons carry their class's type code ("A class the table doesn't give"), through the build
def test_a_class_the_table_doesnt_give_fails_the_cell_and_leaves_no_folder(mini_cell, cone_dem, tmp_path, monkeypatch):
    monkeypatch.setattr(tile, 'TYPE_CODES', {k: v for k, v in tile.TYPE_CODES.items() if k != ('4', '30')})
    monkeypatch.setattr(tile, 'compile_tile', fake_compile(monkeypatch))
    with pytest.raises(ValueError, match='tier 4 class 30'):
        build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    assert not (tmp_path / 'out' / mini_cell).exists()


def test_a_hung_compile_fails_the_cell_and_leaves_no_folder(mini_cell, cone_dem, tmp_path, monkeypatch):
    def hang(*a, **k):
        raise RuntimeError('mkgmap ran over 10 minutes')
    monkeypatch.setattr(tile, 'compile_tile', hang)
    with pytest.raises(RuntimeError):
        build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    assert not (tmp_path / 'out' / mini_cell).exists()


def test_the_built_date_reaches_the_compile(mini_cell, cone_dem, tmp_path, monkeypatch):
    seen = {}

    def compile_tile(cell, built, docs, dest, log=print, **kw):
        seen['built'] = built
        list(docs)
        return 0
    monkeypatch.setattr(tile, 'compile_tile', compile_tile)
    build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None, today=datetime.date(2026, 12, 5))
    assert seen['built'] == '2026-12-05'


@pytest.mark.skipif(not HAS_JAVA, reason='Java is not installed')
def test_a_cell_built_end_to_end_has_a_real_tile(mini_cell, cone_dem, tmp_path):
    entry = build_cell.build(mini_cell, str(tmp_path / 'out'), [cone_dem], log=lambda *_: None)
    data = (tmp_path / 'out' / mini_cell / 'tile.img').read_bytes()
    assert entry['tile']['bytes'] == len(data) and data[0x10:0x16] == b'DSKIMG'
