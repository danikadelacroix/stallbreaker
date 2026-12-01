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

client = TestClient(app_module.app)
STALL = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}


def visitor(day, version=None):
    """The headers a browser sends: its day, and the highest version of it that it has seen."""
    h = {"X-Demo-Day": day}
    if version is not None:
        h["X-Day-Version"] = str(version)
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
