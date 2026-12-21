"""live-read-reread: a live site caught mid-deployment is read again, within bounds (ADR 0056)."""
import json

import pytest

from slope_extracts import publish, site
from sitefake import AREAS, DILLON, NEIGHBOUR, OTHER, URL, artifact, live_version, planned_jobs, state_of
from test_grid import Clock, deployed_live, published, tamper_tile, verify

INDEX = 'tiles/19_-54/index.json'


class Stale:
    """The live site, answering `path` with `old` bytes for its first `n` reads (n None: always)."""
    def __init__(self, live, path, old, n=1):
        self.live, self.path, self.old, self.n = live, path, old, n
        self.reads = 0

    def get(self, url, limit):
        path = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if path == self.path:
            self.reads += 1
            if self.n is None or self.reads <= self.n:
                self.live.requests.append(path)
                return 200, self.old
        return self.live.get(url, limit)


def grown(live):
    """An index the manifest sizes, one byte longer than the earlier one, which stays valid JSON."""
    m = json.loads(live.files['manifest.json'])
    body = live.files[INDEX]
    longer = body.rstrip(b'\n') + b' \n'
    live.files[INDEX] = longer
    m['tiles']['19_-54']['indexBytes'] = len(longer)
    live.files['manifest.json'] = (json.dumps(m, indent=1) + '\n').encode()
    return body


# Requirement: A live site caught mid-deployment is read again
def test_a_tile_index_a_version_behind_is_read_again(tmp_path):
    live = published(tmp_path)
    old = grown(live)
    stale, waits, keep = Stale(live, INDEX, old, n=1), [], {}
    live.requests.clear()
    got = publish.fetch_live(URL, stale.get, keep=keep, sleep=waits.append)
    assert set(got['cells']) == {DILLON}
    assert waits == [20] and stale.reads == 2
    assert live.requests.count('manifest.json') == 2
    # the hash tie keeps the read that passed
    assert keep['tiles']['19_-54'] == live.files[INDEX] and keep['manifest'] == live.files['manifest.json']


# Requirement: A live site caught mid-deployment is read again
def test_a_manifest_a_version_behind_is_read_again(tmp_path):
    live = published(tmp_path)
    old_manifest = live.files['manifest.json']
    grown(live)
    stale, waits = Stale(live, 'manifest.json', old_manifest, n=1), []
    got = publish.fetch_live(URL, stale.get, sleep=waits.append)
    assert got['manifest'] == json.loads(live.files['manifest.json']) and waits == [20]


# Requirement: A live site caught mid-deployment is read again; The live manifest is checked, with its tile indexes
def test_a_mismatch_that_lasts_fails_after_7_reads(tmp_path):
    live = published(tmp_path)
    old = grown(live)
    stale, waits = Stale(live, INDEX, old, n=None), []
    with pytest.raises(RuntimeError, match=r'the live manifest is not valid: tiles/19_-54/index\.json is \d+ bytes'):
        publish.fetch_live(URL, stale.get, sleep=waits.append)
    assert stale.reads == 7 and waits == [20] * 6


# Requirement: A live site caught mid-deployment is read again
@pytest.mark.parametrize('bad', ['wrong tile', 'not json', '404'])
def test_another_failure_is_not_read_again(tmp_path, bad):
    live = published(tmp_path)
    if bad == 'wrong tile':
        tamper_tile(live, lambda d, t: d['coverage'].append('150_-431'))
    elif bad == 'not json':
        m = json.loads(live.files['manifest.json'])
        live.files[INDEX] = b'{' + b' ' * (m['tiles']['19_-54']['indexBytes'] - 1)
    else:
        del live.files[INDEX]
    waits = []
    live.requests.clear()
    with pytest.raises(RuntimeError, match='the live manifest is not valid'):
        publish.fetch_live(URL, live.get, sleep=waits.append)
    assert waits == [] and live.requests.count('manifest.json') == 1


# Requirement: A live site caught mid-deployment is read again
def test_the_manifest_gone_on_a_re_read_fails(tmp_path):
    live = published(tmp_path)
    old = grown(live)
    reads = {'n': 0}

    def get(url, limit):
        path = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if path == 'manifest.json':
            reads['n'] += 1
            if reads['n'] > 1:
                return 404, b''
        if path == INDEX:
            return 200, old
        return live.get(url, limit)
    waits = []
    with pytest.raises(RuntimeError, match='the live manifest is not valid'):
        publish.fetch_live(URL, get, sleep=waits.append)
    assert waits == [20]


# Requirement: A live site caught mid-deployment is read again
def test_a_tile_index_over_4_mib_fails_at_once(tmp_path):
    live = published(tmp_path)
    live.files[INDEX] = b' ' * (publish.MAX_MANIFEST_BYTES + 1)
    waits = []
    with pytest.raises(RuntimeError, match='over'):
        publish.fetch_live(URL, live.get, sleep=waits.append)
    assert waits == []


# Requirement: A live site caught mid-deployment is read again (the plan job waits through the default sleep)
def test_the_plan_job_reads_again(tmp_path, monkeypatch, capsys):
    live = published(tmp_path)
    old = grown(live)
    stale, waits = Stale(live, INDEX, old, n=2), []
    monkeypatch.setattr(publish, '_sleep', waits.append)
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', stale.get)
    assert site.main_plan([]) == 0
    assert waits == [20, 20]


# Requirement: A live site caught mid-deployment is read again ("The hash tie uses the read that passed")
def test_the_deploy_jobs_hash_tie_uses_the_read_that_passed(tmp_path, monkeypatch):
    live = published(tmp_path, cells=(NEIGHBOUR,))
    old = live.files[INDEX]
    artifact(tmp_path, [DILLON])
    from sitefake import run
    _c, out = run(tmp_path, live, name='second')
    live.publish(out)
    assert live.files[INDEX] != old and len(live.files[INDEX]) != len(old)
    artifact(tmp_path, [OTHER])
    stale, waits = Stale(live, INDEX, old, n=1), []
    monkeypatch.setattr(publish, '_sleep', waits.append)
    out3 = tmp_path / 'third'
    publish.assemble(str(tmp_path / 'artifacts'), str(out3), planned_jobs(tmp_path), True, areas=AREAS,
                     site_url=URL, get=stale.get, log=lambda *_: None, state_dir=str(out3) + '-state',
                     plan_manifest_version=live_version(live))
    assert waits == [20]
    tied = state_of(out3) / 'live' / INDEX
    assert tied.read_bytes() == live.files[INDEX]
    assert (state_of(out3) / 'live' / 'manifest.json').read_bytes() == live.files['manifest.json']


# Requirement: A live site caught mid-deployment is read again ("A mismatch that lasts", through the plan job)
def test_the_plan_job_fails_on_a_mismatch_that_lasts(tmp_path, monkeypatch, capsys):
    live = published(tmp_path)
    old = grown(live)
    stale, waits = Stale(live, INDEX, old, n=None), []
    monkeypatch.setattr(publish, '_sleep', waits.append)
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', stale.get)
    assert site.main_plan([]) == 1
    out, err = capsys.readouterr()
    assert 'jobs=' not in out and 'the live manifest is not valid' in err and waits == [20] * 6


# Requirement: A live site caught mid-deployment is read again ("The manifest gone on a re-read", through the plan job)
def test_the_plan_job_fails_when_the_manifest_goes_missing(tmp_path, monkeypatch, capsys):
    live = published(tmp_path)
    old = grown(live)
    reads = {'n': 0}

    def get(url, limit):
        path = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if path == 'manifest.json':
            reads['n'] += 1
            if reads['n'] > 1:
                return 404, b''
        if path == INDEX:
            return 200, old
        return live.get(url, limit)
    monkeypatch.setattr(publish, 'SITE_URL', URL)
    monkeypatch.setattr(publish, 'http_get', get)
    assert site.main_plan([]) == 1
    out, err = capsys.readouterr()
    assert 'jobs=' not in out and 'went missing' in err


# Requirement: The check once deployed reads again a manifest that isn't the one deployed
def test_the_earlier_manifest_once_with_the_tile_indexes(tmp_path):
    live, out, before = deployed_live(tmp_path)
    reads = {'n': 0}

    def get(url, limit):
        if url.split('slope.test/', 1)[1].startswith('manifest.json'):
            reads['n'] += 1
            # the wait sees the deployed manifest; the read made with the tile indexes gets the earlier
            # one once (consistent with its own indexes, which are the same bytes here)
            if reads['n'] == 2:
                return 200, before['manifest.json']
        return live.get(url, limit)
    clock = Clock()
    verify(live, out, clock, get)
    assert reads['n'] == 3 and clock.sleeps == [20]


# Requirement: The check once deployed reads again a manifest that isn't the one deployed
def test_the_earlier_manifest_that_lasts_fails_naming_it(tmp_path):
    live, out, before = deployed_live(tmp_path)
    reads = {'n': 0}

    def get(url, limit):
        if url.split('slope.test/', 1)[1].startswith('manifest.json'):
            reads['n'] += 1
            if reads['n'] >= 2:
                return 200, before['manifest.json']
        return live.get(url, limit)
    clock = Clock()
    live.requests.clear()
    with pytest.raises(RuntimeError, match=r'manifest\.json is not the one deployed'):
        verify(live, out, clock, get)
    assert reads['n'] == 8 and clock.sleeps == [20] * 6
    assert not any(r.startswith('cells/') for r in live.requests)


# Requirement: The check once deployed reads again a manifest that isn't the one deployed (after the wait)
def test_the_re_reads_come_after_the_10_minute_wait(tmp_path):
    live, out, before = deployed_live(tmp_path)
    reads = {'n': 0}

    def get(url, limit):
        if url.split('slope.test/', 1)[1].startswith('manifest.json'):
            reads['n'] += 1
            # the deployed manifest only just before the 10 minutes run out, then the earlier one once
            if reads['n'] <= 29 or reads['n'] == 31:
                return 200, before['manifest.json']
        return live.get(url, limit)
    clock = Clock()
    verify(live, out, clock, get)
    assert clock.now > publish.LIVE_WAIT_SECONDS - publish.LIVE_READ_INTERVAL and clock.sleeps[-1] == 20


# Requirement: The deploy job checks the live site once deployed (a tile index stale past the bounds)
def test_a_tile_index_stale_past_the_bounds_fails_the_check(tmp_path):
    live, out, _b = deployed_live(tmp_path)
    live.files[INDEX] += b' '
    clock = Clock()
    with pytest.raises(RuntimeError, match=r'tiles/19_-54/index\.json'):
        verify(live, out, clock)
    assert clock.sleeps.count(20) == 6


# --- attack tests (task 3.1): a hostile live site and the re-read ----------------------------------

# Requirement: A live site caught mid-deployment is read again
def test_attack_an_endless_mismatch_cannot_stall_a_job(tmp_path):
    live = published(tmp_path)
    flip = {'n': 0}
    old = grown(live)
    new = live.files[INDEX]

    def get(url, limit):
        path = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if path == INDEX:
            flip['n'] += 1
            return 200, (old if flip['n'] % 2 else new + b' ')
        return live.get(url, limit)
    waits = []
    with pytest.raises(RuntimeError):
        publish.fetch_live(URL, get, sleep=waits.append)
    assert sum(waits) == 120 and flip['n'] == 7


# Requirement: A live site caught mid-deployment is read again
def test_attack_a_bad_snapshot_after_a_re_read_still_fails(tmp_path):
    live = published(tmp_path)
    old = grown(live)
    stale = Stale(live, INDEX, old, n=1)
    tamper_tile(live, lambda d, t: d['coverage'].append('150_-431'))
    waits = []
    with pytest.raises(RuntimeError, match='the live manifest is not valid'):
        publish.fetch_live(URL, stale.get, sleep=waits.append)
    assert waits == [20]


# Requirement: A live site caught mid-deployment is read again
def test_attack_an_index_that_grows_over_4_mib_on_a_re_read(tmp_path):
    live = published(tmp_path)
    old = grown(live)
    reads = {'n': 0}

    def get(url, limit):
        path = url.split('slope.test/', 1)[1].split('?', 1)[0]
        if path == INDEX:
            reads['n'] += 1
            if reads['n'] == 1:
                return 200, old
            raise RuntimeError(f'{url} is over {limit} bytes')
        return live.get(url, limit)
    waits = []
    with pytest.raises(RuntimeError, match='over'):
        publish.fetch_live(URL, get, sleep=waits.append)
    assert waits == [20] and reads['n'] == 2
