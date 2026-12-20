"""bc-mrdem-fill: BC's lidar gaps filled from NRCan's MRDEM-30, the `dem30m` fraction, the 2 m layer left
out where there is no lidar, a recipe per source, the credit."""
import json
import math

import numpy as np
import pytest
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds

from slope_extracts import build_cell, cellfile, dem, grid, recipe, site, sources
from conftest import CRS, MINI, cone
from sitefake import DILLON, entry

LEFT_OUT = {'bytes': 0, 'tiers': {'0': {'polygons': 0, 'points': 0}}}
EMPTY = {'bytes': 0, 'tiers': {}}
TODAY = '2026-12-20'
REAL_MRDEM = sources.MRDEM_DTM  # read at import, before conftest's no_real_mrdem replaces it per test
BC_CELL = '206_-472'
BC_AREA = {'id': 'british-columbia', 'name': 'British Columbia', 'source': 'hrdem',
           'boxes': [{'south': 51.51, 'west': -117.99, 'north': 51.74, 'east': -117.76}]}
CO_AREA = {'id': 'colorado', 'name': 'Colorado', 'source': '3dep',
           'boxes': [{'south': 39.51, 'west': -106.24, 'north': 39.74, 'east': -106.01}]}  # DILLON


def frame_box(pad=400):
    s, w, n, e = MINI
    left, bottom, right, top = transform_bounds('EPSG:4326', CRS, w, s, e, n, densify_pts=21)
    return left - pad, bottom - pad, right + pad, top + pad


def write_tif(path, z, left, top, res):
    with rasterio.open(path, 'w', driver='GTiff', width=z.shape[1], height=z.shape[0], count=1, dtype='float32',
                       crs=CRS, transform=from_origin(left, top, res, res), nodata=-32767.0) as dst:
        dst.write(np.where(np.isnan(z), -32767.0, z).astype('float32'), 1)
    return str(path)


@pytest.fixture
def mrdem_plane(tmp_path):
    """A 30 m stand-in for MRDEM-30: a plane rising 40 degrees to the east, over the whole frame."""
    left, bottom, right, top = frame_box(pad=600)
    w, h = int((right - left) / 30), int((top - bottom) / 30)
    xs = (np.arange(w) + 0.5) * 30
    z = np.tile(1000 + xs * math.tan(math.radians(40)), (h, 1)).astype('float32')
    return write_tif(tmp_path / 'mrdem.tif', z, left, top, 30.0)


@pytest.fixture
def mrdem_sea(tmp_path):
    left, bottom, right, top = frame_box(pad=600)
    w, h = int((right - left) / 30), int((top - bottom) / 30)
    return write_tif(tmp_path / 'sea.tif', np.full((h, w), np.nan, dtype='float32'), left, top, 30.0)


@pytest.fixture
def half_cone(tmp_path):
    """1 m lidar over the frame's west half only."""
    left, bottom, right, top = frame_box()
    width, height = int(right - left), int(top - bottom)
    z = cone(width, height, 1.0, left, top, (left + right) / 2, (bottom + top) / 2)
    z[:, width // 2:] = np.nan
    return write_tif(tmp_path / 'half.tif', z, left, top, 1.0)


@pytest.fixture
def hrdem(monkeypatch):
    """An hrdem cell's catalogue: a mosaic tile always; projects as set; the probe answered."""
    state = {'projects': ['BC-Example_2019-1m'], 'tiles': []}
    monkeypatch.setattr(sources, 'hrdem_tiles', lambda *a, **k: list(state['tiles']) or [sources_dtm()])
    monkeypatch.setattr(sources, 'hrdem_projects', lambda *a, **k: list(state['projects']))
    monkeypatch.setattr(sources, 'hrdem_probe', lambda **k: None)

    def refuse(*a, **k):
        raise AssertionError('an hrdem cell read a 3DEP source')
    monkeypatch.setattr(sources, 'lidar_tiles', refuse)
    monkeypatch.setattr(sources, 'dem10m_tiles', refuse)
    return state


def sources_dtm():
    return 'https://canelevation-dem.s3.ca-central-1.amazonaws.com/hrdem-mosaic-1m/2_4-mosaic-1m-dtm.tif'


def spy_mosaic(monkeypatch):
    """Records each mosaic read: (paths, resampling, GDAL_HTTP_TIMEOUT in force)."""
    calls, real = [], dem._mosaic

    def spy(paths, crs, transform, width, height, resampling):
        calls.append((list(paths), resampling, rasterio.env.getenv().get('GDAL_HTTP_TIMEOUT')))
        return real(paths, crs, transform, width, height, resampling)
    monkeypatch.setattr(dem, '_mosaic', spy)
    return calls


def xs_of(path):
    doc = cellfile.loads(path.read_bytes())
    return [x for cls in doc['tiers'].values() for polys in cls.values() for p in polys for ring in p
            for _y, x in cellfile.decode_ring(ring)]


def quiet(*_):
    pass


# --- Each elevation source has its current recipe --------------------------------------------------

def test_each_source_has_its_current_recipe(monkeypatch):
    monkeypatch.setattr(recipe, 'RECIPE', 2)
    monkeypatch.setattr(recipe, 'SOURCE_RECIPE', {'hrdem': 3})
    assert recipe.current('hrdem') == 3 and recipe.current('3dep') == 2
    # "A later shared bump": the greater of the two
    monkeypatch.setattr(recipe, 'RECIPE', 4)
    assert recipe.current('hrdem') == 4 and recipe.current('3dep') == 4


def test_the_plan_compares_a_cell_with_its_own_sources_recipe(monkeypatch):
    monkeypatch.setattr(recipe, 'RECIPE', 2)
    monkeypatch.setattr(recipe, 'SOURCE_RECIPE', {'hrdem': 3})
    tile = {'bytes': 500, 'version': 1}
    live = {'version': 2, 'cells': {c: site.manifest_entry(dict(entry(c, recipe=2, built=TODAY), tile=tile))
                                    for c in (DILLON, BC_CELL)}}
    import datetime
    today = datetime.date.fromisoformat(TODAY)
    assert site.plan([CO_AREA, BC_AREA], live, recipe.current, 48, 3, today=today, tile_version=1) == [[BC_CELL]]
    # "A later shared bump": shared 4 over hrdem's 3 rebuilds a BC cell built at 3
    live['cells'][BC_CELL]['recipe'] = 3
    assert site.plan([CO_AREA, BC_AREA], live, recipe.current, 48, 3, today=today, tile_version=1) == []
    monkeypatch.setattr(recipe, 'RECIPE', 4)
    assert site.plan([BC_AREA], live, recipe.current, 48, 3, today=today, tile_version=1) == [[BC_CELL]]


def test_main_plan_uses_each_sources_recipe(monkeypatch):
    seen = {}
    monkeypatch.setattr(site, 'load_areas', lambda: [BC_AREA])
    from slope_extracts import publish
    monkeypatch.setattr(publish, 'fetch_live', lambda *a, **k: None)
    monkeypatch.setattr(site, 'plan', lambda areas, live, current, *a, **k: seen.setdefault('current', current) and [])
    assert site.main_plan([]) == 0
    assert seen['current'] is recipe.current


def test_an_hrdem_cell_names_its_sources_recipe(mini_cell, mrdem_plane, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(recipe, 'SOURCE_RECIPE', {'hrdem': recipe.RECIPE + 1})
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_plane)
    hrdem['projects'] = []
    e = build_cell.build(mini_cell, str(tmp_path), source='hrdem', log=quiet)
    assert e['recipe'] == recipe.RECIPE + 1


# --- An entry's sources are lidar, dem10m and none, and dem30m on an hrdem cell --------------------

def with_sources(src):
    return dict(entry(DILLON, built=TODAY), sources=src, tile={'bytes': 500, 'version': 1})


@pytest.mark.parametrize('src', [{'lidar': 1.0, 'dem10m': 0.0, 'none': 0.0},
                                 {'lidar': 0, 'dem10m': 0, 'dem30m': 0.9987, 'none': 0.0013}])
def test_both_forms_of_sources_are_accepted_and_kept(src):
    e = site.validate_entry(dict(with_sources(src), cell=DILLON), DILLON, require_tile=True)
    assert site.manifest_entry(e)['sources'] == src


@pytest.mark.parametrize('src', [
    {'lidar': 0, 'dem10m': 0, 'dem30m': float('nan'), 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': True, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': '0.5', 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': {}, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': None, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': 1.5, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': -0.1, 'none': 0},
    {'lidar': 0, 'dem30m': 1, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': 1, 'none': 0, 'dem5m': 0},
    {'lidar': 0, 'dem5m': 1, 'none': 0},
    {'lidar': 0, 'dem10m': 0, 'dem30m': float('inf'), 'none': 0},
])
def test_any_other_sources_are_refused(src):
    with pytest.raises(ValueError, match='sources'):
        site.validate_entry(dict(with_sources(src), cell=DILLON), DILLON)


# --- the plan and the left-out 2 m layer ----------------------------------------------------------

def left_out_cell(cell, src):
    e = dict(entry(cell, recipe=3, built=TODAY), sources=src, tile={'bytes': 500, 'version': 1})
    e['layers'] = dict(e['layers'], **{'t0-2m': dict(LEFT_OUT)})
    return site.manifest_entry(e)


def test_a_bc_cell_with_no_lidar_isnt_rebuilt_for_its_left_out_2m_layer(monkeypatch):
    import datetime
    live = {'version': 2, 'cells': {BC_CELL: left_out_cell(BC_CELL, {'lidar': 0, 'dem10m': 0, 'dem30m': 1, 'none': 0})}}
    assert site.plan([BC_AREA], live, lambda s: 3, 48, 3, today=datetime.date.fromisoformat(TODAY), tile_version=1) == []


@pytest.mark.parametrize('area, cell, src', [
    (BC_AREA, BC_CELL, {'lidar': 0.2, 'dem10m': 0, 'dem30m': 0.8, 'none': 0}),
    (CO_AREA, DILLON, {'lidar': 0, 'dem10m': 1, 'none': 0}),
])
def test_other_whole_cells_with_a_left_out_2m_layer_are_rebuilt(area, cell, src):
    import datetime
    live = {'version': 2, 'cells': {cell: left_out_cell(cell, src)}}
    assert site.plan([area], live, lambda s: 3, 48, 3, today=datetime.date.fromisoformat(TODAY), tile_version=1) == [[cell]]


# --- the MRDEM-30 fill --------------------------------------------------------------------------

def test_the_mrdem_url_is_the_fixed_one():
    assert REAL_MRDEM == 'https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-dtm.tif'


def test_a_cell_partly_covered_by_lidar_takes_mrdem_in_its_gaps(mini_cell, half_cone, mrdem_plane, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_plane)
    hrdem['tiles'] = [half_cone]
    calls = spy_mosaic(monkeypatch)
    e = build_cell.build(mini_cell, str(tmp_path), source='hrdem', log=quiet)
    s = e['sources']
    assert set(s) == {'lidar', 'dem10m', 'dem30m', 'none'} and s['dem10m'] == 0 and s['none'] == 0
    assert 0.3 < s['lidar'] < 0.7 and abs(s['lidar'] + s['dem30m'] - 1) < 1e-3
    assert e['projects'] == ['BC-Example_2019-1m']
    # the fill: cubic, with the 60 s timeout; lidar read as before
    assert ([mrdem_plane], Resampling.cubic, '60') in calls
    assert ([half_cone], Resampling.average, None) in calls
    # slopes in both halves give polygons: the 40 degree plane fills the east half
    s_, w, n_, e_ = MINI
    mid = grid.to_units((w + e_) / 2)
    assert max(xs_of(tmp_path / mini_cell / 't0-3m.json.gz')) > mid + grid.to_units(0.002)
    # some lidar: the 2 m layer is built as usual, its fill included
    assert e['layers']['t0-2m']['bytes'] > 0
    assert max(xs_of(tmp_path / mini_cell / 't0-2m.json.gz')) > mid + grid.to_units(0.002)
    site.validate_entry(json.loads((tmp_path / mini_cell / 'entry.json').read_text()), mini_cell, require_tile=True)


def test_lidar_wins_where_both_cover(mini_cell, half_cone, mrdem_plane):
    z, t, crs, fr, n_lidar = dem.elevation_2m(mini_cell, [half_cone], [mrdem_plane], fill_resampling=Resampling.cubic)
    with rasterio.open(half_cone) as src:
        lidar = np.full(z.shape, np.nan, dtype='float32')
        from rasterio.warp import reproject
        reproject(rasterio.band(src, 1), lidar, dst_transform=t, dst_crs=crs, resampling=Resampling.average,
                  dst_nodata=np.nan)
    has = ~np.isnan(lidar)
    assert has.any() and np.allclose(z[has], lidar[has], atol=0.01)
    assert n_lidar == int(has.sum())
    assert set(fr) == {'lidar', 'fill', 'none'}


def test_a_cell_with_no_lidar_project_is_built_from_mrdem_alone(mini_cell, mrdem_plane, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_plane)
    hrdem['projects'] = []
    calls = spy_mosaic(monkeypatch)
    e = build_cell.build(mini_cell, str(tmp_path), source='hrdem', log=quiet)
    assert [p for c in calls for p in c[0]] == [mrdem_plane]  # no mosaic GeoTIFF read
    assert e['sources'] == {'lidar': 0, 'dem10m': 0, 'dem30m': 1.0, 'none': 0}
    assert e['projects'] == []
    assert e['layers']['t0-3m']['tiers']['0']['polygons'] > 0 and e['layers']['t1-4']['tiers']
    # no lidar: t0-2m left out with the marker, no file, the cell counted as built
    assert e['layers']['t0-2m'] == LEFT_OUT
    names = sorted(p.name for p in (tmp_path / mini_cell).iterdir())
    assert 't0-2m.json.gz' not in names and 't0-3m.json.gz' in names and 't1-4.json.gz' in names
    doc = cellfile.loads((tmp_path / mini_cell / 't0-3m.json.gz').read_bytes())
    assert '35' in doc['tiers']['0']  # the 40 degree plane's band, from the 3 m DEM
    site.validate_entry(json.loads((tmp_path / mini_cell / 'entry.json').read_text()), mini_cell, require_tile=True)


def test_a_cell_mrdem_doesnt_cover_is_empty(mini_cell, mrdem_sea, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_sea)
    hrdem['projects'] = []
    e = build_cell.build(mini_cell, str(tmp_path), source='hrdem', log=quiet)
    assert e['sources'] == {'lidar': 0, 'dem10m': 0, 'dem30m': 0, 'none': 1.0}
    assert e['layers'] == {l: EMPTY for l in ('t0-3m', 't0-2m', 't1-4')}  # "A cell of sea": empty, not left out
    assert sorted(p.name for p in (tmp_path / mini_cell).iterdir()) == ['entry.json']


@pytest.mark.parametrize('projects', [[], ['BC-Example_2019-1m']])
def test_a_cell_fails_when_mrdem_cant_be_read(mini_cell, half_cone, hrdem, tmp_path, monkeypatch, projects):
    monkeypatch.setattr(sources, 'MRDEM_DTM', str(tmp_path / 'missing-mrdem.tif'))
    hrdem['projects'] = projects
    hrdem['tiles'] = [half_cone]
    monkeypatch.setattr(build_cell, '_http_exists', lambda u: False)  # never used to drop MRDEM
    from rasterio.errors import RasterioIOError
    with pytest.raises(RasterioIOError, match='missing-mrdem'):
        build_cell.build(mini_cell, str(tmp_path / 'out'), source='hrdem', log=quiet)
    assert not (tmp_path / 'out' / mini_cell).exists()


def test_a_3dep_cell_with_no_lidar_keeps_its_2m_layer(mini_cell, mrdem_plane, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'lidar_tiles', lambda *a, **k: [])
    monkeypatch.setattr(sources, 'dem10m_tiles', lambda *a, **k: [mrdem_plane])
    monkeypatch.setattr(build_cell, '_http_exists', lambda u: True)
    calls = spy_mosaic(monkeypatch)
    e = build_cell.build(mini_cell, str(tmp_path), source='3dep', log=quiet)
    assert set(e['sources']) == {'lidar', 'dem10m', 'none'} and e['sources']['dem10m'] == 1.0
    assert e['layers']['t0-2m']['bytes'] > 0 and e['recipe'] == recipe.current('3dep')
    assert ([mrdem_plane], Resampling.bilinear, None) in calls  # the US fill is unchanged


def test_a_split_cell_with_no_lidar_leaves_out_each_quarters_2m_layer(mini_cell, mrdem_plane, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_plane)
    hrdem['projects'] = []
    real = build_cell._encode

    def whole_t03m_too_large(doc):  # the whole cell's t0-3m is over a limit; its quarters' are not
        raw, data, over = real(doc)
        if doc['layer'] == 't0-3m' and 'quarter' not in doc:
            over = over + ['too large (test)']
        return raw, data, over
    monkeypatch.setattr(build_cell, '_encode', whole_t03m_too_large)
    e = build_cell.build(mini_cell, str(tmp_path / 'b'), source='hrdem', log=quiet)
    assert 'quarters' in e
    for q, qe in e['quarters'].items():
        l3 = qe['layers']['t0-3m']
        assert qe['layers']['t0-2m'] == (LEFT_OUT if l3['bytes'] else EMPTY), q
        assert not (tmp_path / 'b' / mini_cell / q / 't0-2m.json.gz').exists()
    site.validate_entry(json.loads((tmp_path / 'b' / mini_cell / 'entry.json').read_text()), mini_cell, require_tile=True)


# --- The site carries its sources notice -----------------------------------------------------------

def test_the_notice_and_attribution_name_mrdem():
    text = site.license_text({DILLON: entry(DILLON)})
    assert 'HRDEM' in text and 'MRDEM' in text
    assert 'Contains information licensed under the Open Government Licence – Canada.' in text
    for name in ('USGS 3D Elevation Program', 'HRDEM', 'MRDEM', 'Open Government Licence – Canada'):
        assert name in site.ATTRIBUTION


# --- conformance review: the rule on counted lidar pixels, the real recipe numbers, the read error, the
# live tile-index check

@pytest.fixture
def lidar_speck(tmp_path):
    """1 m lidar over a 12 x 12 m patch only: well under 0.005 % of the frame, so its rounded share is 0."""
    left, bottom, right, top = frame_box()
    cx, cy = (left + right) / 2, (bottom + top) / 2
    z = np.full((12, 12), 1500.0, dtype='float32')
    return write_tif(tmp_path / 'speck.tif', z, cx, cy, 1.0)


# Requirement: An hrdem cell with no lidar leaves out its 2 m layer ("A cell with some lidar")
def test_a_few_lidar_pixels_keep_the_2m_layer(mini_cell, lidar_speck, mrdem_plane, hrdem, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MRDEM_DTM', mrdem_plane)
    hrdem['tiles'] = [lidar_speck]
    e = build_cell.build(mini_cell, str(tmp_path), source='hrdem', log=quiet)
    assert e['sources']['lidar'] == 0  # rounded to 0 ...
    assert e['layers']['t0-2m']['bytes'] > 0  # ... but there is lidar: t0-2m is built
    assert (tmp_path / mini_cell / 't0-2m.json.gz').exists()


# Requirement: Each elevation source has its current recipe (the numbers this change sets)
def test_this_change_moves_hrdem_to_recipe_3_and_leaves_3dep_at_2():
    assert recipe.current('hrdem') == 3 and recipe.current('3dep') == 2


# Requirement: An hrdem cell fails when MRDEM-30 can't be read (the read itself fails it)
def test_the_failure_is_the_mrdem_read(mini_cell, hrdem, tmp_path, monkeypatch):
    from rasterio.errors import RasterioIOError
    monkeypatch.setattr(sources, 'MRDEM_DTM', str(tmp_path / 'missing-mrdem.tif'))
    hrdem['projects'] = []
    with pytest.raises(RasterioIOError, match='missing-mrdem'):
        build_cell.build(mini_cell, str(tmp_path / 'out'), source='hrdem', log=quiet)


# Requirement: An entry's sources are lidar, dem10m and none, and dem30m on an hrdem cell (the live check)
def test_the_live_tile_index_check_accepts_and_keeps_dem30m():
    bc = dict(entry(BC_CELL, recipe=3, built=TODAY), tile={'bytes': 500, 'version': 1},
              sources={'lidar': 0, 'dem10m': 0, 'dem30m': 0.9987, 'none': 0.0013})
    co = dict(entry(DILLON, recipe=2, built=TODAY), tile={'bytes': 500, 'version': 1})
    cells = {BC_CELL: site.manifest_entry(bc), DILLON: site.manifest_entry(co)}
    tiles = site.build_tiles([CO_AREA, BC_AREA], cells)
    m = site.build_manifest([CO_AREA, BC_AREA], tiles, {t: 100 for t in tiles}, {})
    for t, doc in tiles.items():
        got = site.validate_tile_index(json.loads(json.dumps(doc)), t, m['tiles'][t])
        for c, e in got.items():
            assert e['sources'] == cells[c]['sources']
    bad = json.loads(json.dumps(tiles[grid.tile_of(BC_CELL)]))
    bad['cells'][BC_CELL]['sources']['dem30m'] = 2
    with pytest.raises(ValueError):
        site.validate_tile_index(bad, grid.tile_of(BC_CELL), m['tiles'][grid.tile_of(BC_CELL)])
