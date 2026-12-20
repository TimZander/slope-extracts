"""slow-cell-guards: tier 0 made block by block, a time limit per cell, and the retry list."""
import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import numpy as np
import pytest
from rasterio.transform import from_origin
from rasterio.warp import transform as warp_transform

from slope_extracts import build_cell, classes, dem, grid, publish, recipe, site, sources

import sitefake
from sitefake import AREAS, DILLON, NEIGHBOUR, OTHER, URL, FakeSite, deployed, planned_jobs, state_of

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --- Requirement: Tier 0 polygons are made block by block ------------------------------------------

def test_the_block_is_2304_m_a_whole_number_of_pixels_at_every_size():
    assert recipe.BLOCK_M == 2304.0
    assert recipe.BLOCK_M % recipe.GRID_SNAP_M == 0
    for res in (2.0, 3.0, *(3.0 * p['factor'] for p in recipe.LOW_TIERS)):
        assert recipe.BLOCK_M % res == 0 and recipe.GRID_SNAP_M % res == 0


def test_tier0_is_cut_in_blocks_and_tiers_1_to_4_are_not():
    assert recipe.TIER0_BANDS_3M['block_m'] == recipe.BLOCK_M
    assert recipe.TIER0_BANDS_2M['block_m'] == recipe.BLOCK_M
    assert recipe.TIER0_CLIFFS['block_m'] == recipe.BLOCK_M
    for p in recipe.LOW_TIERS:
        assert 'block_m' not in p
        assert p['cliffs'] is None or 'block_m' not in p['cliffs']


def test_the_blocks_fall_on_fixed_lines():
    # origin 460,152 m (a multiple of 72), 2 m pixels: the line at 460,800 m is column 324
    t = from_origin(460152.0, 4399488.0, 2.0, 2.0)
    blocks = classes.blocks(t, 1000, 600, 2304.0)
    cols = sorted({b[2] for b in blocks} | {b[3] for b in blocks})
    rows = sorted({b[0] for b in blocks} | {b[1] for b in blocks})
    assert cols == [0, 324, 1000]
    # rows: the line at northing 4,398,336 (1,909 x 2,304) is row (4,399,488 - 4,398,336) / 2 = 576
    assert rows == [0, 576, 600]
    assert len(blocks) == 4


# ("Neighbouring cells cut alike")
def test_neighbouring_frames_cut_at_the_same_lines():
    def lines(left, top, res, w, h):
        t = from_origin(left, top, res, res)
        xs = {left + c * res for b in classes.blocks(t, w, h, 2304.0) for c in (b[2], b[3])}
        ys = {top - r * res for b in classes.blocks(t, w, h, 2304.0) for r in (b[0], b[1])}
        return xs - {left, left + w * res}, ys - {top, top - h * res}
    a = lines(455040.0, 4401000.0, 2.0, 4000, 2000)
    b = lines(460152.0, 4401000.0, 2.0, 4000, 2000)
    overlap = lambda xs: {x for x in xs if 460152.0 < x < 455040.0 + 8000}
    assert overlap(a[0]) == overlap(b[0]) == {460800.0}
    assert a[1] == b[1]
    assert all(x % 2304.0 == 0 for x in a[0] | b[0])


def _utm_x(poly, crs):
    pts = [p for ring in poly for p in ring]
    lats = [y * 360 / 2 ** 24 for y, _x in pts]
    lons = [x * 360 / 2 ** 24 for _y, x in pts]
    xs, _ys = warp_transform('EPSG:4326', crs, lons, lats)
    return min(xs), max(xs)


# ("A region across a block line")
def test_a_region_across_a_block_line_is_one_polygon_each_side(mini_cell):
    crs, t, w, h = dem.utm_frame(mini_cell, 2.0)
    cls = np.ones((h, w), dtype='uint8')
    whole = classes.polygons(cls, t, crs, mini_cell, [30], [30], 1.8, 8.0)
    assert len(whole[30]) == 1
    # a small block so lines fall inside the mini cell
    cut = classes.polygons(cls, t, crs, mini_cell, [30], [30], 1.8, 8.0, block_m=288.0)
    assert len(cut[30]) > 1
    lines = [x for x in np.arange(0, 1e6, 288.0) if t.c < x < t.c + w * t.a]
    for poly in cut[30]:
        lo, hi = _utm_x(poly, crs)
        assert not any(lo < x - 5 and hi > x + 5 for x in lines)


# ("Tiers 1-4 stay whole")
def test_the_build_cuts_tier0_only(mini_cell, cone_dem, tmp_path, monkeypatch):
    seen = []
    real = classes.polygons

    def spy(*a, **k):
        seen.append(k.get('block_m'))
        return real(*a, **k)
    monkeypatch.setattr(classes, 'polygons', spy)
    build_cell.build(mini_cell, str(tmp_path / 'o'), [cone_dem], log=lambda *_: None)
    # tier 0: cliffs, bands at 2 m, bands at 3 m; tiers 1-4: tier 1's cliffs and four tiers' bands
    assert sorted(seen, key=str) == sorted([2304.0] * 3 + [None] * 5, key=str)


# --- Requirement: A cell's build ends after 60 minutes --------------------------------------------

def test_the_limit_is_60_minutes():
    assert build_cell.CELL_SECONDS == 3600


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # a zombie (reaped by no one in the test) counts as gone
    try:
        with open(f'/proc/{pid}/stat') as fh:
            return fh.read().split(') ', 1)[1][0] != 'Z'
    except OSError:
        return False


def _script(body):
    return [sys.executable, '-c', textwrap.dedent(body)]


def _run(cells, tmp_path, command, seconds):
    out = tmp_path / 'o'
    areas = tmp_path / 'areas.json'
    areas.write_text(json.dumps(AREAS))
    runner = lambda c, args, state: build_cell.run_child(c, args, state, seconds=seconds, command=command)
    rc = build_cell.main(list(cells) + ['--out', str(out), '--areas', str(areas)], run_cell=runner)
    return rc, out


# ("A cell that runs too long", "A cell ended while it compiles its tile")
def test_a_cell_past_its_limit_is_ended_with_what_it_started(tmp_path, capsys):
    pidfile = tmp_path / 'grandchild.pid'

    def command(cell, args, state):
        if cell != DILLON:
            return _script(f"""
                import os
                os.makedirs(os.path.join({args.out!r}, {cell!r}))
                open(os.path.join({args.out!r}, {cell!r}, 'entry.json'), 'w').write('{{}}')
            """)
        # a cell that writes a layer, starts a long child (mkgmap's stand-in) and never ends
        return _script(f"""
            import os, subprocess, time
            os.makedirs(os.path.join({args.out!r}, {cell!r}))
            open(os.path.join({args.out!r}, {cell!r}, 't0-3m.json.gz'), 'wb').write(b'x')
            p = subprocess.Popen(['sleep', '300'])
            open({str(pidfile)!r}, 'w').write(str(p.pid))
            print('{cell}: 2 m mosaic', flush=True)
            time.sleep(300)
        """)
    t0 = time.monotonic()
    rc, out = _run([DILLON, OTHER, NEIGHBOUR], tmp_path, command, seconds=2)
    assert time.monotonic() - t0 < 30
    assert rc == 1
    assert json.loads((out / 'failed.json').read_text()) == [DILLON]
    assert not (out / DILLON).exists()
    assert (out / OTHER / 'entry.json').exists() and (out / NEIGHBOUR / 'entry.json').exists()
    assert not _alive(int(pidfile.read_text()))
    err = capsys.readouterr().err
    assert f'::error::cell {DILLON} failed: its build ran over 2 seconds and was ended' in err


# ("A cell's process fails")
@pytest.mark.parametrize('how', ['error', 'signal 9'])
def test_a_cell_whose_process_fails_leaves_no_folder(tmp_path, capsys, how):
    def command(cell, args, state):
        end = 'raise SystemExit(1)' if how == 'error' else 'os.kill(os.getpid(), 9)'
        if cell == DILLON:
            return _script(f"""
                import os
                os.makedirs(os.path.join({args.out!r}, {cell!r}))
                open(os.path.join({args.out!r}, {cell!r}, 't0-3m.json.gz'), 'wb').write(b'x')
                {end}
            """)
        return _script(f"""
            import os
            os.makedirs(os.path.join({args.out!r}, {cell!r}))
        """)
    rc, out = _run([DILLON, OTHER], tmp_path, command, seconds=30)
    assert rc == 1
    assert json.loads((out / 'failed.json').read_text()) == [DILLON]
    assert not (out / DILLON).exists() and (out / OTHER).exists()
    if how == 'signal 9':
        assert f'::error::cell {DILLON} failed: its process was ended by signal 9' in capsys.readouterr().err


def test_each_cell_runs_in_a_new_unbuffered_process_of_its_own(tmp_path):
    areas = tmp_path / 'areas.json'
    areas.write_text(json.dumps(AREAS))
    args = build_cell.parse_args([DILLON, '--out', str(tmp_path / 'o'), '--areas', str(areas), '--dem', 'a.tif'])
    cmd = build_cell.child_command(DILLON, args, str(tmp_path / 'state.json'))
    assert cmd[:4] == [sys.executable, '-u', '-m', 'slope_extracts.build_cell']
    assert '--one' in cmd and cmd[cmd.index('--one') + 1] == DILLON
    assert cmd[cmd.index('--state') + 1] == str(tmp_path / 'state.json')
    assert cmd[cmd.index('--dem') + 1] == 'a.tif'
    seen = {}
    real = subprocess.Popen

    def popen(cmd, **k):
        seen.update(k)
        return real([sys.executable, '-c', 'pass'], **k)
    import unittest.mock
    with unittest.mock.patch.object(build_cell.subprocess, 'Popen', popen):
        ok, _why = build_cell.run_child(DILLON, args, str(tmp_path / 'state.json'))
    assert ok and seen.get('start_new_session') is True


def test_a_real_child_builds_a_cell(mini_cell, cone_dem, tmp_path, monkeypatch):
    """The child entry point builds one cell, as the parent's process would have."""
    monkeypatch.setattr(build_cell, 'build', lambda c, out, dem_paths=None, source='3dep', **k:
                        os.makedirs(os.path.join(out, c)) or {})
    areas = tmp_path / 'areas.json'
    areas.write_text(json.dumps(AREAS))
    rc = build_cell.main(['--one', DILLON, '--out', str(tmp_path / 'o'), '--areas', str(areas),
                          '--state', str(tmp_path / 'state.json')])
    assert rc == 0 and (tmp_path / 'o' / DILLON).is_dir()


# ("The catalogue fails in one cell's process")
def test_a_catalogue_failure_carries_to_the_next_cells_process(tmp_path, monkeypatch):
    import socket
    monkeypatch.setattr(sources, '_CATALOGUE_DOWN', None, raising=False)
    monkeypatch.setattr(sources.time, 'sleep', lambda s: None)
    calls = []

    def opener(req, timeout=None):
        calls.append(req.full_url)
        raise socket.timeout('timed out')
    monkeypatch.setattr(sources.urllib.request, 'urlopen', opener)
    state = str(tmp_path / 'state.json')
    with pytest.raises(RuntimeError):
        build_cell.with_job_state(state, lambda: sources._post_json('https://x.test/a', {}))
    assert len(calls) == 4
    # a new process: the module starts afresh
    monkeypatch.setattr(sources, '_CATALOGUE_DOWN', None, raising=False)
    with pytest.raises(RuntimeError, match="didn't answer earlier in this job"):
        build_cell.with_job_state(state, lambda: sources._post_json('https://x.test/b', {}))
    assert len(calls) == 4


@pytest.mark.parametrize('body', [b'{"catalogue_down": "x"', b'', b'[1]', b'{"catalogue_down": 3}'])
def test_a_job_state_file_that_cant_be_read_records_no_failure(tmp_path, monkeypatch, body):
    monkeypatch.setattr(sources, '_CATALOGUE_DOWN', None, raising=False)
    state = tmp_path / 'state.json'
    state.write_bytes(body)
    assert build_cell.with_job_state(str(state), lambda: sources._CATALOGUE_DOWN) is None


def test_the_job_state_file_is_outside_the_artifact(tmp_path, monkeypatch):
    seen = []
    areas = tmp_path / 'areas.json'
    areas.write_text(json.dumps(AREAS))
    out = tmp_path / 'o'
    build_cell.main([DILLON, '--out', str(out), '--areas', str(areas)],
                    run_cell=lambda c, a, s: seen.append(s) or (True, ''))
    assert seen and not os.path.abspath(seen[0]).startswith(os.path.abspath(out) + os.sep)
    assert sorted(os.listdir(out)) == ['jobs.txt']


# --- Requirement: The build log shows each line as it is printed -----------------------------------

def test_the_build_step_runs_python_unbuffered():
    text = open(os.path.join(ROOT, '.github', 'workflows', 'build.yml')).read()
    step = text.split('- name: Build the cells', 1)[1].split('\n      - ', 1)[0]
    assert '/bin/python" -u -m slope_extracts.build_cell' in step
    assert text.count('slope_extracts.build_cell') == 1


# --- Requirement: The site lists the cells that failed ---------------------------------------------

def retry_doc(cells):
    return {'format': 'slope-retry', 'version': 1, 'cells': cells}


@pytest.fixture
def live(monkeypatch):
    monkeypatch.delenv('GITHUB_OUTPUT', raising=False)
    return FakeSite()


def run(tmp_path, live, name='site', jobs=None, had_manifest=None, areas=None):
    return sitefake.run(tmp_path, live, name=name, jobs=jobs, had_manifest=had_manifest, areas=areas)


def retry_of(out):
    return json.loads((out / 'retry.json').read_text())


def fail_in_job(tmp_path, built, failed):
    root = sitefake.artifact(tmp_path, built)
    (root / 'jobs.txt').write_text(' '.join(built + failed))
    return [' '.join(built + failed)]


def first_site(tmp_path, live, cells=(DILLON,)):
    sitefake.artifact(tmp_path, list(cells))
    _c, out = run(tmp_path, live, name='first')
    live.publish(out)
    return out


def test_the_first_deploy_writes_an_empty_list(tmp_path, live):
    out = first_site(tmp_path, live)
    assert retry_of(out) == retry_doc([])
    assert 'retry.json' not in live.requests


# ("A cell fails")
def test_a_failed_cell_is_listed(tmp_path, live):
    first_site(tmp_path, live)
    jobs = fail_in_job(tmp_path, [OTHER], [NEIGHBOUR])
    changed, out = run(tmp_path, live, 'second', jobs=jobs)
    assert changed is True
    assert retry_of(out) == retry_doc([NEIGHBOUR])
    assert (out / 'retry.json').read_bytes() == site.retry_bytes([NEIGHBOUR])


# ("A listed cell builds")
def test_a_listed_cell_that_builds_leaves_the_list(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes([OTHER, NEIGHBOUR])
    live.set_hashes()
    sitefake.artifact(tmp_path, [OTHER])
    _c, out = run(tmp_path, live, 'second')
    assert retry_of(out) == retry_doc([NEIGHBOUR])


# ("A job leaves no artifact")
def test_a_job_with_no_artifact_adds_nothing(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes([NEIGHBOUR])
    live.set_hashes()
    sitefake.artifact(tmp_path, [OTHER])
    _c, out = run(tmp_path, live, 'second', jobs=[OTHER, '158_-427 158_-428'])
    assert retry_of(out) == retry_doc([NEIGHBOUR])


def test_a_listed_cell_no_area_covers_is_dropped(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes(['0_0', NEIGHBOUR])
    live.set_hashes()
    sitefake.artifact(tmp_path, [OTHER])
    _c, out = run(tmp_path, live, 'second')
    assert retry_of(out) == retry_doc([NEIGHBOUR])


# Requirement: Deploying adds to the live site ("A cell fails alone")
def test_a_cell_that_fails_alone_deploys_the_list(tmp_path, live):
    first_site(tmp_path, live)
    before = dict(live.files)
    jobs = fail_in_job(tmp_path, [], [OTHER])
    changed, out = run(tmp_path, live, 'second', jobs=jobs)
    assert changed is True
    assert retry_of(out) == retry_doc([OTHER])
    live.publish(out)
    changed_files = {k for k in set(before) | set(live.files) if before.get(k) != live.files.get(k)}
    assert changed_files == {'retry.json', 'hashes.json'}


# ("Nothing built")
def test_a_run_whose_failed_cells_are_listed_already_deploys_nothing(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes([OTHER])
    live.set_hashes()
    jobs = fail_in_job(tmp_path, [], [OTHER])
    changed, out = run(tmp_path, live, 'second', jobs=jobs)
    assert changed is False and not out.exists()


def test_nothing_built_and_nothing_failed_deploys_nothing(tmp_path, live):
    first_site(tmp_path, live)
    live.requests.clear()
    (tmp_path / 'artifacts').mkdir(exist_ok=True)
    for p in (tmp_path / 'artifacts').iterdir():
        import shutil
        shutil.rmtree(p)
    changed, _out = run(tmp_path, live, 'second', jobs=[])
    assert changed is False


# Requirement: The site lists its files' hashes; The site sets its CORS and cache headers
def test_the_list_is_a_file_of_the_site_with_a_five_minute_cache(tmp_path, live):
    out = first_site(tmp_path, live)
    assert 'retry.json' in deployed(out)
    assert '/retry.json' in json.loads(live.files['hashes.json'])['files']
    rules = site.HEADERS.split('\n\n')
    match = [r for r in rules if r.strip().split('\n')[0].strip() == '/retry.json']
    assert len(match) == 1 and 'max-age=300' in match[0]


# Requirement: A deploy reads back only what it needs ("A run after a run")
def test_a_deploy_reads_the_live_list(tmp_path, live):
    first_site(tmp_path, live)
    live.requests.clear()
    sitefake.artifact(tmp_path, [OTHER])
    run(tmp_path, live, 'second')
    assert 'retry.json' in live.requests


# --- Requirement: The retry list read back is checked ----------------------------------------------

def test_a_404_lists_no_cell():
    assert publish.fetch_retry(URL, FakeSite().get) == []


BAD_RETRY = [
    ('../x', retry_doc(['../x'])),
    ('slash', retry_doc(['158_-425/a'])),
    ('number', retry_doc([158])),
    ('twice', retry_doc([DILLON, DILLON])),
    ('order', retry_doc([OTHER, DILLON])),
    ('extra key', dict(retry_doc([]), more=1)),
    ('format', dict(retry_doc([]), format='slope-hashes')),
    ('version', dict(retry_doc([]), version=2)),
    ('not a list', retry_doc('158_-425')),
    ('not an object', [DILLON]),
]


@pytest.mark.parametrize('name,doc', BAD_RETRY, ids=[b[0] for b in BAD_RETRY])
def test_attack_a_list_not_of_its_form_is_refused(name, doc):
    with pytest.raises(ValueError):
        site.validate_retry(doc)
    s = FakeSite({'retry.json': json.dumps(doc).encode()})
    with pytest.raises(RuntimeError, match='retry.json is not valid'):
        publish.fetch_retry(URL, s.get)


def test_attack_a_list_that_is_not_json_is_refused():
    s = FakeSite({'retry.json': b'<html>'})
    with pytest.raises(RuntimeError, match='retry.json is not valid'):
        publish.fetch_retry(URL, s.get)


def test_attack_a_list_over_1_mib_is_refused():
    s = FakeSite({'retry.json': b' ' * (1024 * 1024 + 1)})
    with pytest.raises(RuntimeError):
        publish.fetch_retry(URL, s.get)
    assert publish.MAX_RETRY_BYTES == 1024 * 1024


def test_attack_an_answer_other_than_200_or_404_is_refused():
    def get(url, limit):
        raise RuntimeError(f'{url} answered 403')
    with pytest.raises(RuntimeError):
        publish.fetch_retry(URL, get)


def test_a_good_list_is_read():
    s = FakeSite({'retry.json': site.retry_bytes([OTHER, DILLON])})
    assert publish.fetch_retry(URL, s.get) == [DILLON, OTHER]


# ("A list not of its form")
def test_a_broken_list_fails_the_plan(tmp_path, monkeypatch, capsys):
    live = FakeSite()
    first_site(tmp_path, live)
    live.files['retry.json'] = json.dumps(retry_doc(['../x'])).encode()
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', live.get)
    assert site.main_plan([]) == 1
    assert 'retry.json is not valid' in capsys.readouterr().err


def test_a_broken_list_fails_the_deploy(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = json.dumps(retry_doc(['../x'])).encode()
    sitefake.artifact(tmp_path, [OTHER])
    with pytest.raises(RuntimeError, match='retry.json is not valid'):
        run(tmp_path, live, 'second')


# ("No live manifest")
def test_no_live_manifest_reads_no_list(tmp_path, monkeypatch, capsys):
    live = FakeSite({'retry.json': b'<html>placeholder</html>'})
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', live.get)
    assert site.main_plan([]) == 0
    assert 'retry.json' not in live.requests
    jobs = fail_in_job(tmp_path, [DILLON], [OTHER])
    _c, out = run(tmp_path, live, 'first', jobs=jobs, had_manifest=False)
    assert 'retry.json' not in live.requests
    assert retry_of(out) == retry_doc([OTHER])


def test_the_lists_hash_entry_is_not_checked(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes([NEIGHBOUR])  # hashes.json still gives the earlier one
    sitefake.artifact(tmp_path, [OTHER])
    _c, out = run(tmp_path, live, 'second')
    assert retry_of(out) == retry_doc([NEIGHBOUR])
    checks = json.loads((state_of(out) / 'checks.json').read_text())
    assert all('retry' not in json.dumps(v) for v in checks.values())


# --- Requirement: The plan builds failed cells last ------------------------------------------------

# ("A failed cell behind new work")
def test_a_listed_cell_is_built_after_every_other():
    order = site.site_coverage(AREAS)
    chunks = site.plan(AREAS, None, recipe.RECIPE, 48, 3, retry=[order[0]])
    cells = [c for chunk in chunks for c in chunk]
    assert cells == order[1:49]


# ("A failed cell with nothing ahead")
def test_a_listed_cell_with_nothing_ahead_is_built(tmp_path):
    live = FakeSite()
    first_site(tmp_path, live)
    l = publish.fetch_live(URL, live.get)
    cov = site.site_coverage(AREAS)
    # every covered cell but one built with the current recipe and its tile
    done = dict(next(iter(l['cells'].values())))
    l['cells'] = {c: dict(done, cell=c) for c in cov if c != OTHER}
    chunks = site.plan(AREAS, l, done['recipe'], 48, 3, today=__import__('datetime').date.fromisoformat(done['built']),
                       retry=[OTHER])
    assert chunks == [[OTHER]]


def test_the_plan_reads_the_list(tmp_path, monkeypatch, capsys):
    live = FakeSite()
    first_site(tmp_path, live)
    order = site.site_coverage(AREAS)
    live.files['retry.json'] = site.retry_bytes([order[0]])
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', live.get)
    assert site.main_plan([]) == 0
    out = capsys.readouterr().out
    jobs = json.loads(out.split('jobs=', 1)[1].split('\n', 1)[0])
    assert order[0] not in ' '.join(jobs).split()


# --- Requirement: The deploy job checks the live site once deployed --------------------------------

class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s


def _retry_only_deploy(tmp_path, live):
    first_site(tmp_path, live)
    before = dict(live.files)
    jobs = fail_in_job(tmp_path, [], [OTHER])
    _c, out = run(tmp_path, live, 'second', jobs=jobs)
    live.publish(out)
    (out / 'hashes.json').write_bytes(live.files['hashes.json'])
    return out, before


# ("A deployment that changes only the retry list")
def test_a_deploy_changing_only_the_list_waits_for_it(tmp_path, live):
    out, before = _retry_only_deploy(tmp_path, live)
    assert before['manifest.json'] == live.files['manifest.json']
    reads = {'n': 0}

    def get(url, limit):
        name = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if name in ('hashes.json', 'retry.json'):
            reads['n'] += 1
            if reads['n'] <= 3:
                return 200, before[name]
        return live.get(url, limit)
    clock = Clock()
    publish.verify_live(str(out), URL, get, sleep=clock.sleep, clock=lambda: clock.now)
    assert len(clock.sleeps) >= 1


def test_a_list_that_never_goes_live_fails_naming_it(tmp_path, live):
    out, before = _retry_only_deploy(tmp_path, live)
    live.files['retry.json'] = before['retry.json']
    clock = Clock()
    with pytest.raises(RuntimeError, match='retry.json is not the one deployed'):
        publish.verify_live(str(out), URL, live.get, sleep=clock.sleep, clock=lambda: clock.now)
    assert 590 <= clock.now <= 640


# --- conformance review: the scenarios' THENs asserted directly ------------------------------------

MINI_LINE = 4384512.0  # a multiple of 2,304 m inside the mini cell's frame (northing, EPSG:26913)


def _utm_y(poly, crs):
    pts = [p for ring in poly for p in ring]
    lats = [y * 360 / 2 ** 24 for y, _x in pts]
    lons = [x * 360 / 2 ** 24 for _y, x in pts]
    _xs, ys = warp_transform('EPSG:4326', crs, lons, lats)
    return min(ys), max(ys)


def _sides(polys, crs, line):
    spans = [_utm_y(p, crs) for p in polys]
    assert not any(lo < line - 5 and hi > line + 5 for lo, hi in spans)
    return [s for s in spans if s[1] <= line + 5], [s for s in spans if s[0] >= line - 5]


# ("A region across a block line"), at the production block size
def test_a_region_across_a_real_block_line_has_a_polygon_each_side(mini_cell):
    crs, t, w, h = dem.utm_frame(mini_cell, 2.0)
    assert t.f - h * t.a < MINI_LINE < t.f
    cls = np.ones((h, w), dtype='uint8')
    cut = classes.polygons(cls, t, crs, mini_cell, [30], [30], 1.8, 8.0, block_m=recipe.BLOCK_M)
    south, north = _sides(cut[30], crs, MINI_LINE)
    assert south and north


# ("Neighbouring cells cut alike")
def test_neighbouring_cells_cut_a_region_at_the_same_line(monkeypatch):
    from conftest import MINI
    s, w, n, e = MINI
    mid = (w + e) / 2
    bounds = {'A': (s, w, n, mid), 'B': (s, mid, n, e)}
    monkeypatch.setattr(grid, 'cell_bounds', lambda c: bounds[c])
    monkeypatch.setattr(recipe, 'BUFFER_M', 200.0)
    for c in ('A', 'B'):
        crs, t, wd, ht = dem.utm_frame(c, 2.0)
        cls = np.ones((ht, wd), dtype='uint8')
        polys = classes.polygons(cls, t, crs, c, [30], [30], 1.8, 8.0, block_m=recipe.BLOCK_M)[30]
        south, north = _sides(polys, crs, MINI_LINE)
        assert south and north
        # each keeps its own side of the cell edge
        units = grid.to_units(mid)
        xs = [x for p in polys for ring in p for _y, x in ring]
        assert (max(xs) <= units + 1) if c == 'A' else (min(xs) >= units - 1)


# ("Tiers 1-4 stay whole")
def test_a_tier1_region_of_5_km_is_one_polygon(monkeypatch):
    monkeypatch.setattr(grid, 'cell_bounds', lambda c: (39.58, -106.18, 39.64, -106.11))
    monkeypatch.setattr(recipe, 'BUFFER_M', 200.0)
    p = recipe.LOW_TIERS[0]
    res = 3.0 * p['factor']
    crs, t, w, h = dem.utm_frame('X', res)
    assert w * res > 5000 and h * res > 5000
    # a plane at 37 degrees: one 35-40 region over the whole frame
    z = (np.arange(w, dtype='float32') * res * np.tan(np.radians(37.0)))[None, :].repeat(h, 0)
    polys = build_cell._layer_bands(z, t, crs, 'X', dict(p, res=res))
    assert len(polys[35]) == 1


# Requirement: The build log shows each line as it is printed ("A cell ended at its limit")
def test_a_cells_own_lines_reach_the_log_before_it_is_ended(tmp_path, capfd):
    def command(cell, args, state):
        # the real child command's interpreter and flags, with a stand-in for the module
        return build_cell.child_command(cell, args, state)[:2] + ['-c', textwrap.dedent(f"""
            import sys, time
            print('{cell}: 7 lidar tile(s)')
            print('{cell}: 2 m mosaic')
            time.sleep(300)
        """)]
    rc, _out = _run([DILLON], tmp_path, command, seconds=2)
    assert rc == 1
    out, err = capfd.readouterr()
    assert f'{DILLON}: 7 lidar tile(s)' in out and f'{DILLON}: 2 m mosaic' in out
    assert f'::error::cell {DILLON} failed: its build ran over 2 seconds and was ended' in err


# Requirement: The retry list read back is checked ("The first run after this change")
def test_a_live_site_without_a_list_plans_as_before_and_gets_one(tmp_path, monkeypatch, capsys):
    live = FakeSite()
    first_site(tmp_path, live)
    del live.files['retry.json']
    live.set_hashes()
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', live.get)
    assert site.main_plan([]) == 0
    jobs = json.loads(capsys.readouterr().out.split('jobs=', 1)[1].split('\n', 1)[0])
    # main_plan reads the repository's own areas.json
    order = [c for c in site.site_coverage(site.load_areas()) if c != DILLON]
    assert ' '.join(jobs).split() == order[:48]
    sitefake.artifact(tmp_path, [OTHER])
    _c, out = run(tmp_path, live, 'second')
    assert retry_of(out) == retry_doc([])


# conformance review C5: an uncovered listed cell is dropped even when nothing was built
def test_an_uncovered_listed_cell_is_dropped_when_nothing_was_built(tmp_path, live):
    first_site(tmp_path, live)
    live.files['retry.json'] = site.retry_bytes(['0_0'])
    live.set_hashes()
    import shutil
    shutil.rmtree(tmp_path / 'artifacts')
    (tmp_path / 'artifacts').mkdir()
    changed, out = run(tmp_path, live, 'second', jobs=[])
    assert changed is True and retry_of(out) == retry_doc([])


# security review: the list's form is exact
@pytest.mark.parametrize('doc', [dict(retry_doc([]), version=True), retry_doc(['1٥_2'])])
def test_attack_a_list_with_a_boolean_version_or_other_digits_is_refused(doc):
    with pytest.raises(ValueError):
        site.validate_retry(doc)


def test_a_list_that_answers_5xx_once_is_read_again(monkeypatch):
    monkeypatch.setattr('time.sleep', lambda s: None)
    s = FakeSite({'retry.json': site.retry_bytes([DILLON])})
    calls = []

    def get(url, limit):
        calls.append(url)
        if len(calls) == 1:
            raise RuntimeError(f'{url} answered 503')
        return s.get(url, limit)
    assert publish.fetch_retry(URL, get) == [DILLON]
