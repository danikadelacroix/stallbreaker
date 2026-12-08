"""Checks on each visitor's own demo day (spec 117). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, days  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
STALL = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
OTHER_SHORTAGE = {"ro_id": "RO-1007", "part_id": "TMG-TNS"}


def visitor(day, version=None, shared=False):
    """The headers a browser sends: its day, the highest version of it that it has seen, and whether the day is shared across devices."""
    h = {"X-Demo-Day": day}
    if version is not None:
        h["X-Day-Version"] = str(version)
    if shared:
        h["X-Day-Shared"] = "1"
    return h


def version(response):
    return int(response.headers["X-Day-Version"])


class StandInStore:
    """Takes the place of the private storage in tests. Saved versions can be read back, never overwritten."""

    def __init__(self):
        self.blobs, self.puts, self.gets = {}, 0, 0

    def put(self, key, data):
        if key in self.blobs:
            raise days.StoreConflict(key)
        self.blobs[key] = bytes(data)
        self.puts += 1

    def get(self, key):
        self.gets += 1
        return self.blobs.get(key)


@pytest.fixture
def store():
    """Storage is set up, and this process starts as a fresh server copy."""
    stand_in = StandInStore()
    days.forget_local()
    days.store = stand_in
    yield stand_in
    days.store = None
    days.forget_local()


def test_two_visitors_have_separate_days():
    a, b = "a1" * 16, "b2" * 16
    client.post("/api/reset", headers=visitor(a))
    client.post("/api/reset", headers=visitor(b))
    assert client.post("/api/stalls", json=STALL, headers=visitor(a)).status_code == 200
    assert client.get("/api/day", headers=visitor(a)).json()["open_proposal_id"] is not None
    assert client.get("/api/day", headers=visitor(b)).json()["open_proposal_id"] is None, "a stall in one day is not in another"
    client.post("/api/reset", headers=visitor(b))
    assert client.get("/api/day", headers=visitor(a)).json()["open_proposal_id"] is not None, "a reset touches only its own day"


def test_no_id_uses_the_shared_day_and_a_bad_id_is_refused():
    mine = "c3" * 16
    client.post("/api/reset")
    client.post("/api/reset", headers=visitor(mine))
    client.post("/api/clock", json={"now_min": 200})
    assert client.get("/api/day").json()["now_min"] == 200
    assert client.get("/api/day", headers=visitor(mine)).json()["now_min"] == 150
    for bad in ("../../etc/passwd", "ABCDEF0123456789ABCD", "abc", "g" * 32, "a" * 65):
        assert client.get("/api/day", headers={"X-Demo-Day": bad}).status_code == 400, bad


def test_a_change_raises_the_version_and_a_read_does_not(store):
    day = "d4" * 16
    v1 = version(client.post("/api/reset", headers=visitor(day)))
    saved = store.puts
    read = client.get("/api/day", headers=visitor(day, v1))
    assert version(read) == v1 and store.puts == saved, "a read keeps the version and saves nothing"
    v2 = version(client.post("/api/clock", json={"now_min": 180}, headers=visitor(day, v1)))
    assert v2 == v1 + 1 and store.puts == saved + 1


def test_a_fresh_server_copy_loads_the_day_from_storage(store):
    day = "e5" * 16
    v = version(client.post("/api/reset", headers=visitor(day)))
    v = version(client.post("/api/stalls", json=STALL, headers=visitor(day, v)))
    days.forget_local()  # a new server copy: no open databases, no local files
    seen = client.get("/api/day", headers=visitor(day, v)).json()
    assert seen["open_proposal_id"] is not None, "the stall reported on another copy is there"


def test_a_server_copy_that_is_behind_catches_up(store):
    day = "f6" * 16
    v1 = version(client.post("/api/reset", headers=visitor(day)))
    v2 = version(client.post("/api/clock", json={"now_min": 180}, headers=visitor(day, v1)))
    days.forget_local()
    caught_up = client.get("/api/day", headers=visitor(day, v1))
    assert caught_up.json()["now_min"] == 180 and version(caught_up) == v2
    assert version(client.get("/api/day", headers=visitor(day))) == v2
    stale = client.post("/api/clock", json={"now_min": 220}, headers=visitor(day, v1))
    assert stale.status_code == 409 and version(stale) == v2
    assert client.get("/api/day", headers=visitor(day)).json()["now_min"] == 180


def test_receipt_retry_from_an_old_day_revision_preserves_receipt(store):
    day = "f8" * 16
    ordered = client.post("/api/precheck/order", headers=visitor(day, 0))
    assert ordered.status_code == 200
    job = next(o for o in ordered.json()["day"]["orders"] if o["id"] == "RO-1017")
    part = next(p for p in job["parts"] if p["part_id"] == "TMG-TNS")
    req = part["request"]
    body = {"ro_id": job["id"], "part_id": part["part_id"], "answer": "received",
            "request_id": req["request_id"], "request_revision": req["revision"]}
    tab = visitor(day, version(ordered))
    first = client.post("/api/requests/answer", headers=tab, json=body)
    retry = client.post("/api/requests/answer", headers=tab, json=body)
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json()
    assert version(first) == version(retry) == version(ordered) + 1
    stale = client.post("/api/requests/answer", headers=tab, json={**body, "answer": "confirmed"})
    assert stale.status_code == 409
    assert store.puts == 2


def reported_shortages(day):
    rows = days.connection(day).execute("SELECT ro_id, part_id FROM reported_shortages")
    return {tuple(row) for row in rows}


def test_two_tabs_can_report_using_the_same_day_revision(store):
    day = "c8" * 16
    base = version(client.get("/api/day", headers=visitor(day)))
    tab = visitor(day, base)
    first = client.post("/api/shortages", json=STALL, headers=tab)
    second = client.post("/api/shortages", json=OTHER_SHORTAGE, headers=tab)
    duplicate = client.post("/api/shortages", json=STALL, headers=tab)
    assert (first.status_code, second.status_code, duplicate.status_code) == (200, 200, 200)
    assert first.json() == duplicate.json() == STALL
    assert second.json() == OTHER_SHORTAGE
    assert version(second) == version(duplicate) == base + 2
    assert store.puts == 2
    days.forget_local()
    visible = client.get("/api/day", headers=visitor(day, base + 2)).json()
    assert visible["open_proposal_id"] is None
    assert {(o["id"], p["part_id"]) for o in visible["orders"] for p in o["parts"] if p["reported_missing"]} == {
        tuple(STALL.values()), tuple(OTHER_SHORTAGE.values()),
    }
    assert reported_shortages(day) == {tuple(STALL.values()), tuple(OTHER_SHORTAGE.values())}


def test_report_retries_a_competing_saved_revision(store, monkeypatch):
    day = "d8" * 16
    tab = visitor(day, 0)
    assert client.post("/api/shortages", json=STALL, headers=tab).status_code == 200
    winning_key = days._key(day, 1)
    winner = store.blobs.pop(winning_key)
    days.forget_local()
    put = store.put
    attempted = []

    def race(key, data):
        attempted.append(key)
        if key == winning_key:
            put(key, winner)
        put(key, data)

    monkeypatch.setattr(store, "put", race)
    response = client.post("/api/shortages", json=OTHER_SHORTAGE, headers=tab)
    assert response.status_code == 200, response.text
    assert version(response) == 2
    assert attempted == [winning_key, days._key(day, 2)]
    days.forget_local()
    assert client.get("/api/day", headers=visitor(day, 2)).status_code == 200
    assert reported_shortages(day) == {tuple(STALL.values()), tuple(OTHER_SHORTAGE.values())}


def test_report_stops_after_two_saved_revision_retries(store, monkeypatch):
    day = "e8" * 16
    attempts = []

    def conflict(key, data):
        attempts.append(key)
        raise days.StoreConflict(key)

    monkeypatch.setattr(store, "put", conflict)
    response = client.post("/api/shortages", json=STALL, headers=visitor(day, 0))
    assert response.status_code == 409
    assert attempts == [days._key(day, 1)] * 3
    assert reported_shortages(day) == set()
    assert days.version_of(day) == 0


def test_storage_conflict_restores_local_state_and_next_read_loads_winner(store, monkeypatch):
    day = "a7" * 16
    put = store.put
    base = client.post("/api/clock", json={"now_min": 160}, headers=visitor(day, 0))
    assert base.status_code == 200
    path = days._key(day, 2)
    winner = client.post("/api/clock", json={"now_min": 180}, headers=visitor(day, 1))
    assert winner.status_code == 200
    winning_snapshot = store.blobs.pop(path)
    days.forget_local()

    def race(key, data):
        put(key, winning_snapshot)
        put(key, data)

    monkeypatch.setattr(store, "put", race)
    loser = client.post("/api/clock", json={"now_min": 200}, headers=visitor(day, 1))
    assert loser.status_code == 409
    assert days.version_of(day) == 1
    read = client.get("/api/day", headers=visitor(day))
    assert version(read) == 2 and read.json()["now_min"] == 180


def test_failed_storage_write_leaves_warm_and_cold_workers_at_last_saved_revision(store, monkeypatch):
    day = "b7" * 16
    base = client.post("/api/clock", json={"now_min": 160}, headers=visitor(day, 0))
    assert base.status_code == 200

    def unavailable(key, data):
        raise OSError("storage unavailable")

    monkeypatch.setattr(store, "put", unavailable)
    failed = client.post("/api/clock", json={"now_min": 220}, headers=visitor(day, 1))
    assert failed.status_code == 503
    assert client.get("/api/day", headers=visitor(day)).json()["now_min"] == 160
    days.forget_local()
    assert client.get("/api/day", headers=visitor(day)).json()["now_min"] == 160


# Spec 123: storage is read only when needed, and one day can be used from several devices.

def on_another_copy(day, v, path, body=None, shared=False):
    """A change made through a different server copy: storage gets the new version, and this copy is put back as it was."""
    before = days.snapshot(day)
    r = client.post(path, json=body, headers=visitor(day, v, shared))
    assert r.status_code == 200, r.text
    days.restore(day, before)
    return version(r)


@pytest.fixture
def clock(monkeypatch):
    """The time the server copy goes by when it decides whether to look in storage again."""
    now = [1000.0]
    monkeypatch.setattr(days, "_now", lambda: now[0])
    return now


def test_a_refresh_from_one_browser_reads_nothing_from_storage(store):
    day = "c8" * 16
    v = version(client.post("/api/reset", headers=visitor(day, 0)))
    r = client.post("/api/stalls", json=STALL, headers=visitor(day, v))
    v, proposal_id = version(r), r.json()["id"]
    reads = store.gets
    for _ in range(5):  # what the three role screens ask for every 4 seconds
        for path in ("/api/day", "/api/roles", "/api/log", "/api/precheck", f"/api/proposals/{proposal_id}"):
            assert client.get(path, headers=visitor(day, v)).status_code == 200, path
    assert store.gets == reads, "a browser that does not share its day already knows its newest version"


def test_a_shared_day_looks_for_newer_versions_every_few_seconds(store, clock):
    day = "d9" * 16
    v1 = version(client.post("/api/reset", headers=visitor(day, 0)))
    clock[0] += 60
    v2 = on_another_copy(day, v1, "/api/clock", {"now_min": 180})
    alone = client.get("/api/day", headers=visitor(day, v1))
    assert version(alone) == v1 and alone.json()["now_min"] == 150, "a day that is not shared is not looked up"
    shared = client.get("/api/day", headers=visitor(day, v1, shared=True))
    assert version(shared) == v2 and shared.json()["now_min"] == 180, "a shared day finds the version another copy saved"

    v3 = on_another_copy(day, v2, "/api/clock", {"now_min": 200})
    reads = store.gets
    for _ in range(4):
        soon = client.get("/api/day", headers=visitor(day, v2, shared=True))
        assert version(soon) == v2
    assert store.gets == reads, "it looked less than 4 seconds ago"
    clock[0] += 4.1
    later = client.get("/api/day", headers=visitor(day, v2, shared=True))
    assert version(later) == v3 and later.json()["now_min"] == 200


def test_a_second_device_joins_and_both_see_each_other(store, clock):
    day = "e0" * 16
    v = version(client.post("/api/reset", headers=visitor(day, 0)))
    v = version(client.post("/api/stalls", json=STALL, headers=visitor(day, v, shared=True)))  # the first device reports a stall
    days.forget_local()  # the second device reaches a server copy that has never seen this day
    clock[0] += 60
    joined = client.get("/api/day", headers=visitor(day, 0, shared=True))
    assert joined.status_code == 200 and version(joined) == v
    proposal = joined.json()["open_proposal_id"]
    assert proposal is not None, "the second device sees the day as it is, not a fresh one"

    clock[0] += 60
    v2 = on_another_copy(day, v, f"/api/proposals/{proposal}/dismiss", shared=True)  # the second device closes it, through another copy
    clock[0] += 4.1
    first = client.get("/api/day", headers=visitor(day, v, shared=True))
    assert version(first) == v2 and first.json()["open_proposal_id"] is None, "the first device sees what the second did"


def test_a_device_that_is_behind_cannot_change_the_day(store, clock):
    day = "f1" * 16
    v1 = version(client.post("/api/reset", headers=visitor(day, 0)))
    clock[0] += 60
    v2 = on_another_copy(day, v1, "/api/clock", {"now_min": 180}, shared=True)
    late = client.post("/api/clock", json={"now_min": 240}, headers=visitor(day, v1, shared=True))
    assert late.status_code == 409, "this copy and this device were both behind: the create-only write decides"
    clock[0] += 4.1
    seen = client.get("/api/day", headers=visitor(day, v1, shared=True))
    assert version(seen) == v2 and seen.json()["now_min"] == 180, "nothing was lost, and the device now sees the newer day"
    again = client.post("/api/clock", json={"now_min": 240}, headers=visitor(day, v2, shared=True))
    assert again.status_code == 200 and version(again) == v2 + 1


def test_start_is_saved_when_another_worker_saves_first(store, monkeypatch):
    day = "ab" * 16
    tab = visitor(day, 1)
    assert version(client.post("/api/reset", headers=visitor(day, 0))) == 1
    base = days.snapshot(day)
    winner = client.post("/api/notes/flag", headers={**tab, "X-Role": "technician", "X-Person": "Riya"},
                         json={"ro_id": "RO-1014", "what": "help"})
    assert winner.status_code == 200, winner.text
    winning_key = days._key(day, 2)
    winning_snapshot = store.blobs.pop(winning_key)
    days.restore(day, base)
    put = store.put

    def race(key, data):
        if key == winning_key:
            put(key, winning_snapshot)
        put(key, data)

    monkeypatch.setattr(store, "put", race)
    started = client.post("/api/jobs/RO-1014/start", headers={**tab, "X-Role": "technician", "X-Person": "Riya"})
    assert started.status_code == 200, started.text
    assert version(started) == 3
    days.forget_local()
    manager = visitor(day, 3)
    orders = client.get("/api/day", headers=manager).json()["orders"]
    assert next(o for o in orders if o["id"] == "RO-1014")["started_min"] == 150
    log = client.get("/api/log", headers=manager).json()
    assert [e["kind"] for e in log[:2]] == ["job_started", "flag_sent"]
