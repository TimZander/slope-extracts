"""Compiled tiles on the site (change prebuilt-cell-tiles): the entry's `tile`, the deploy job's checks of
`tile.img`, the file count and the plan's compiled-tile rule."""
import datetime
import json
import os
import subprocess
import sys

import pytest

from slope_extracts import grid, publish, site
import sitefake
from sitefake import (AREAS, DILLON, EMPTY, FAKE_TILE, OTHER, URL, FakeSite, artifact, deployed, entry, fake_cell,
                      fake_split_cell, planned_jobs, run, state_of)

TODAY = datetime.date(2026, 11, 24)
HTML = b'<html><script>alert(1)</script></html>'


@pytest.fixture
def live(monkeypatch):
    monkeypatch.delenv('GITHUB_OUTPUT', raising=False)
    return FakeSite()


def set_entry(cdir, fn):
    e = json.loads((cdir / 'entry.json').read_text())
    fn(e)
    (cdir / 'entry.json').write_text(json.dumps(e))


# --- Requirement: A cell's entry gives its compiled tile ------------------------------------------

def test_a_cells_tile_entry_reaches_its_tile_index(tmp_path, live):
    artifact(tmp_path, [DILLON])
    _changed, out = run(tmp_path, live)
    idx = json.loads((out / 'tiles' / '19_-54' / 'index.json').read_text())
    assert idx['cells'][DILLON]['tile'] == {'bytes': len(FAKE_TILE), 'version': 1}
    assert set(idx['cells'][DILLON]) == {'recipe', 'built', 'sources', 'projects', 'layers', 'tile'}
    assert (out / 'cells' / DILLON / 'tile.img').read_bytes() == FAKE_TILE


def test_a_split_cells_tile_is_beside_its_quarters(tmp_path, live):
    artifact(tmp_path, [], split=[DILLON])
    _changed, out = run(tmp_path, live)
    idx = json.loads((out / 'tiles' / '19_-54' / 'index.json').read_text())
    e = idx['quartered'][DILLON]
    assert e['tile'] == {'bytes': len(FAKE_TILE), 'version': 1}
    assert all(set(q) == {'layers'} for q in e['quarters'].values())
    assert (out / 'cells' / DILLON / 'tile.img').exists() and not list((out / 'cells' / DILLON).glob('*/tile.img'))


def test_a_build_jobs_entry_without_a_tile(tmp_path):
    root = artifact(tmp_path, [DILLON], tile=None)
    set_entry(root / DILLON, lambda e: e.pop('tile'))
    with pytest.raises(RuntimeError, match='tile'):
        run(tmp_path, FakeSite())


@pytest.mark.parametrize('bad', [{'bytes': 0, 'version': 1, 'url': 'x'}, {'bytes': 0}, {'bytes': -1, 'version': 1},
                                 {'bytes': 0, 'version': 0}, {'bytes': '9', 'version': 1}, {'bytes': 0, 'version': True},
                                 None, []])
def test_a_tile_entry_not_of_its_form(tmp_path, bad):
    root = artifact(tmp_path, [DILLON], tile=None)
    set_entry(root / DILLON, lambda e: e.__setitem__('tile', bad))
    with pytest.raises(RuntimeError, match='tile'):
        run(tmp_path, FakeSite())


def test_a_live_entry_from_before_tiles_is_valid(tmp_path, live):
    # a first run publishes DILLON; its live entry then loses `tile`, as a cell built before tiles has none
    artifact(tmp_path, [DILLON], tile=None)
    _c, out = run(tmp_path, live)
    live.publish(out)
    idx = json.loads(live.files['tiles/19_-54/index.json'])
    del idx['cells'][DILLON]['tile']
    sitefake_edit_index(live, '19_-54', idx)
    got = publish.fetch_live(URL, live.get)
    assert 'tile' not in got['cells'][DILLON]
    artifact(tmp_path, [OTHER])
    _c, out2 = run(tmp_path, live, name='site2')
    idx2 = json.loads((out2 / 'tiles' / '19_-54' / 'index.json').read_text())
    assert 'tile' not in idx2['cells'][DILLON]


def sitefake_edit_index(live, t, idx):
    body = (json.dumps(idx, indent=1) + '\n').encode()
    live.files[f'tiles/{t}/index.json'] = body
    m = json.loads(live.files['manifest.json'])
    m['tiles'][t]['indexBytes'] = len(body)
    live.files['manifest.json'] = (json.dumps(m, indent=1) + '\n').encode()
    live.set_hashes()


# --- Requirement: A tile passes the deploy job's checks only as an IMG of its entry's size --------
# (attack tests: what a compromised build job could upload as a tile)

def test_not_an_img(tmp_path):
    html = HTML + bytes(len(FAKE_TILE) - len(HTML))
    root = artifact(tmp_path, [DILLON])
    (root / DILLON / 'tile.img').write_bytes(html)
    with pytest.raises(RuntimeError, match='not a Garmin IMG'):
        run(tmp_path, FakeSite())


def test_a_tile_its_entry_doesnt_give(tmp_path):
    root = artifact(tmp_path, [DILLON], tile=None)
    (root / DILLON / 'tile.img').write_bytes(FAKE_TILE)
    with pytest.raises(RuntimeError, match='not exactly'):
        run(tmp_path, FakeSite())


def test_a_tile_missing(tmp_path):
    root = artifact(tmp_path, [DILLON])
    os.remove(root / DILLON / 'tile.img')
    with pytest.raises(RuntimeError, match='not exactly'):
        run(tmp_path, FakeSite())


def test_a_tile_as_a_symbolic_link(tmp_path):
    root = artifact(tmp_path, [DILLON])
    (tmp_path / 'real.img').write_bytes(FAKE_TILE)
    os.remove(root / DILLON / 'tile.img')
    os.symlink(tmp_path / 'real.img', root / DILLON / 'tile.img')
    with pytest.raises(RuntimeError, match='regular file'):
        run(tmp_path, FakeSite())


def test_a_tile_of_another_size_than_its_entry(tmp_path):
    root = artifact(tmp_path, [DILLON])
    (root / DILLON / 'tile.img').write_bytes(FAKE_TILE + b'x')
    with pytest.raises(RuntimeError, match='size'):
        run(tmp_path, FakeSite())


def test_a_tile_over_20_mib(tmp_path):
    big = FAKE_TILE + bytes(publish.MAX_FILE_BYTES + 1 - len(FAKE_TILE))
    artifact(tmp_path, [DILLON], tile=big)
    with pytest.raises(RuntimeError, match='tile'):
        run(tmp_path, FakeSite())


def test_a_tile_inside_a_quarter(tmp_path):
    root = artifact(tmp_path, [], split=[DILLON])
    (root / DILLON / grid.quarters(DILLON)[0] / 'tile.img').write_bytes(FAKE_TILE)
    with pytest.raises(RuntimeError, match='not exactly'):
        run(tmp_path, FakeSite())


def test_a_split_cell_without_a_tile_is_accepted(tmp_path, live):
    artifact(tmp_path, [], split=[DILLON])
    root = tmp_path / 'artifacts' / 'cells-0'
    os.remove(root / DILLON / 'tile.img')
    set_entry(root / DILLON, lambda e: e.__setitem__('tile', {'bytes': 0, 'version': 1}))
    _c, out = run(tmp_path, live)
    assert not (out / 'cells' / DILLON / 'tile.img').exists()


@pytest.mark.parametrize('data', [b'', bytes(16), bytes(16) + b'DSKIM', b'DSKIMG' + bytes(100), HTML])
def test_the_tile_check_by_structure(data):
    with pytest.raises(RuntimeError, match='not a Garmin IMG'):
        publish.check_cell_bytes(data, DILLON, 'tile')
    publish.check_cell_bytes(FAKE_TILE, DILLON, 'tile')


# --- kept tiles read back (Requirements: A deploy reads back only what it needs; A deploy uploads only
# the files Cloudflare lacks, through the tile check)

def two_runs(tmp_path, live, hashes=True):
    artifact(tmp_path, [DILLON])
    _c, out = run(tmp_path, live)
    live.publish(out, hashes=hashes)
    artifact(tmp_path, [OTHER])
    return run(tmp_path, live, name='site2')


def test_a_kept_tile_is_kept_by_its_hash(tmp_path, live):
    _c, out = two_runs(tmp_path, live)
    kept = json.loads((state_of(out) / 'kept.json').read_text())
    assert f'/cells/{DILLON}/tile.img' in kept
    assert f'cells/{DILLON}/tile.img' in deployed(out)


def test_a_kept_tile_hashes_json_doesnt_list_is_read_back_and_checked(tmp_path, live):
    artifact(tmp_path, [DILLON])
    _c, out = run(tmp_path, live)
    live.publish(out, hashes=False)
    artifact(tmp_path, [OTHER])
    _c, out2 = run(tmp_path, live, name='site2')
    assert (out2 / 'cells' / DILLON / 'tile.img').read_bytes() == FAKE_TILE
    assert f'cells/{DILLON}/tile.img' in live.requests


def test_a_kept_tile_read_back_that_isnt_an_img(tmp_path, live):
    artifact(tmp_path, [DILLON])
    _c, out = run(tmp_path, live)
    live.publish(out, hashes=False)
    live.files[f'cells/{DILLON}/tile.img'] = HTML + bytes(len(FAKE_TILE) - len(HTML))
    artifact(tmp_path, [OTHER])
    with pytest.raises(RuntimeError, match='not a Garmin IMG'):
        run(tmp_path, live, name='site2')


CHECKER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'deploy', 'check_cell.py')


def check(path, data):
    return subprocess.run([sys.executable, '-I', CHECKER, path], input=data, capture_output=True).returncode


def test_the_upload_steps_checker_takes_a_tile():
    # A kept tile re-read: "A kept tile read back" passes, an HTML page of its size doesn't
    assert check(f'/cells/{DILLON}/tile.img', FAKE_TILE) == 0
    assert check(f'/cells/{DILLON}/tile.img', HTML + bytes(len(FAKE_TILE) - len(HTML))) == 1
    assert check(f'/cells/{DILLON}/316_-850/tile.img', FAKE_TILE) == 1  # a tile is never a quarter's
    assert check(f'/cells/{DILLON}/tile.json.gz', FAKE_TILE) == 1


# --- Requirement: The site holds at most 19,000 files ("Counting a split cell's files") ----------

def test_counting_a_split_cells_files():
    whole = site.manifest_entry(dict(entry(DILLON), tile={'bytes': 500, 'version': 1}))
    split = {k: v for k, v in entry(OTHER).items() if k != 'layers'}
    split['quarters'] = {q: {'layers': dict(entry(OTHER)['layers'])} for q in grid.quarters(OTHER)}
    split['quarters'][grid.quarters(OTHER)[0]]['layers']['t0-2m'] = dict(sitefake.LEFT_OUT)
    split['tile'] = {'bytes': 500, 'version': 1}
    split = site.manifest_entry(split)
    assert len(site.files_of(DILLON, whole)) == 4
    assert len(site.files_of(OTHER, split)) == 12
    assert site.files_of(DILLON, whole)[-1] == (f'cells/{DILLON}/tile.img', None, 'tile', 500)


def test_a_tile_of_no_bytes_is_no_file():
    e = site.manifest_entry(dict(entry(DILLON), tile={'bytes': 0, 'version': 1}))
    assert [f[2] for f in site.files_of(DILLON, e)] == ['t0-3m', 't0-2m', 't1-4']


# --- Requirement: A cell lacks its compiled tile until built with the current compiled-tile version
# (and the modified "A run builds missing and stale cells, at most 48")

def box(rows, cols):
    return {'south': rows[0] / 4 + 0.01, 'north': (rows[1] + 1) / 4 - 0.01,
            'west': cols[0] / 4 + 0.01, 'east': (cols[1] + 1) / 4 - 0.01}


def only(cells):
    return [{'id': 'x', 'name': 'X', 'source': '3dep',
             'boxes': [box((grid.parse_cell(c)[0],) * 2, (grid.parse_cell(c)[1],) * 2) for c in cells]}]


def live_with(cells):
    return {'version': 2, 'cells': {c: site.manifest_entry(e) for c, e in cells.items()}}


def plan(cells, tile_version=1):
    return site.plan(only(list(cells)), live_with(cells), 2, 48, 3, today=TODAY, tile_version=tile_version)


def built(cell, tile=None, layers=None):
    e = dict(entry(cell, recipe=2, built=TODAY.isoformat()))
    if layers is not None:
        e['layers'] = layers
    if tile is not None:
        e['tile'] = tile
    return e


def test_a_cell_from_before_this_change():
    assert plan({DILLON: built(DILLON)}) == [[DILLON]]


def test_a_flat_cell_from_before_this_change():
    flat = {l: dict(EMPTY) for l in site.LAYERS}
    assert plan({DILLON: built(DILLON, layers=flat)}) == []


def test_a_flat_split_cell_from_before_this_change():
    e = {k: v for k, v in built(DILLON).items() if k != 'layers'}
    e['quarters'] = {q: {'layers': {l: dict(EMPTY) for l in site.LAYERS}} for q in grid.quarters(DILLON)}
    assert plan({DILLON: e}) == []


def test_a_split_cell_with_polygons_in_one_quarter():
    e = {k: v for k, v in built(DILLON).items() if k != 'layers'}
    e['quarters'] = {q: {'layers': {l: dict(EMPTY) for l in site.LAYERS}} for q in grid.quarters(DILLON)}
    e['quarters'][grid.quarters(DILLON)[3]]['layers']['t1-4'] = dict(entry(DILLON)['layers']['t1-4'])
    assert plan({DILLON: e}) == [[DILLON]]


def test_a_cell_with_polygons_only_in_t0_2m_needs_no_tile():
    layers = {'t0-3m': dict(EMPTY), 't1-4': dict(EMPTY), 't0-2m': dict(entry(DILLON)['layers']['t0-2m'])}
    assert plan({DILLON: built(DILLON, layers=layers)}) == []


def test_a_compiled_tile_of_an_older_version():
    assert plan({DILLON: built(DILLON, tile={'bytes': 3_000_000, 'version': 1})}, tile_version=2) == [[DILLON]]


def test_a_flat_cell_with_the_current_compiled_tile_version():
    flat = {l: dict(EMPTY) for l in site.LAYERS}
    assert plan({DILLON: built(DILLON, layers=flat, tile={'bytes': 0, 'version': 1})}) == []


def test_a_flat_cell_with_an_old_tile_version_needs_none():
    flat = {l: dict(EMPTY) for l in site.LAYERS}
    assert plan({DILLON: built(DILLON, layers=flat, tile={'bytes': 0, 'version': 1})}, tile_version=2) == []


def test_a_left_out_tile_isnt_built_again():
    # "A tile too large": bytes 0 at the current version
    assert plan({DILLON: built(DILLON, tile={'bytes': 0, 'version': 1})}) == []


def test_nothing_left():
    assert plan({DILLON: built(DILLON, tile={'bytes': 500, 'version': 1})}) == []


def test_main_plan_uses_the_current_tile_version(monkeypatch):
    from slope_extracts import tile
    seen = {}
    monkeypatch.setattr(site, 'plan', lambda *a, **k: seen.update(k) or [])
    monkeypatch.setattr(publish, 'fetch_live', lambda *a, **k: None)
    site.main_plan([])
    assert seen['tile_version'] == tile.TILE_VERSION
