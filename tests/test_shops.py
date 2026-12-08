"""Checks for two shops (spec 144). Run:  .venv/bin/python -m pytest -q"""
import os
import shutil
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, days, db, repo, seed  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking and for which shop
LAKE = {"X-Shop": "lake"}
MANAGER, PARTS, POOJA = {"X-Role": "manager"}, {"X-Role": "parts"}, {"X-Role": "technician", "X-Person": "Pooja"}  # Main Street: no shop named
L_MANAGER = {**LAKE, "X-Role": "manager", "X-Person": "lake-manager"}
L_PARTS = {**LAKE, "X-Role": "parts", "X-Person": "lake-parts"}
ASHA = {**LAKE, "X-Role": "technician", "X-Person": "Asha"}
STALL = {"ro_id": "RO-2014", "part_id": "WTR-GSK"}  # Lakeside's water pump job has no gasket kit on the shelf
NOT_HERE = "not signed in to this shop"


def get(path, who, status=200, **params):
    r = client.get(path, headers=who, params=params or None)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, who, body=None, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def fresh():
    post("/api/reset", MANAGER)
    post("/api/reset", L_MANAGER)


def all_of(manager, parts):
    """Everything a shop's desk is sent."""
    return (get("/api/day", manager), get("/api/log", manager), get("/api/roles", manager), get("/api/stock", parts),
            get("/api/feed", manager), get("/api/feed", parts), get("/api/customers", manager))


def booked_twice(day):
    taken = {}
    for o in day["orders"]:
        for who in (o["technician"], o["bay"]):
            taken.setdefault(who, []).append((o["start_min"], o["end_min"], o["id"]))
    for s in day["segments"]:
        for who in ((s["technician"], s["bay"]) if s["kind"] == "done" else (s["bay"],)):
            taken.setdefault(who, []).append((s["start_min"], s["end_min"], f"{s['ro_id']} {s['kind']}"))
    out = []
    for who, spans in taken.items():
        spans.sort()
        out += [(who, a[2], b[2]) for a, b in zip(spans, spans[1:]) if a[1] > b[0]]
    return out


def test_two_shops_hold_different_people_and_orders():
    fresh()
    shops = client.get("/api/shops").json()  # nobody is signed in yet
    assert shops == [{"id": "main", "name": "Main Street", "technicians": 10, "bays": 10, "orders": 40},
                     {"id": "lake", "name": "Lakeside", "technicians": 6, "bays": 6, "orders": 24}]
    main, lake = client.get("/api/people").json(), client.get("/api/people", headers=LAKE).json()
    assert (main["store"]["name"], lake["store"]["name"]) == ("Main Street", "Lakeside")
    assert [s["name"] for s in main["staff"]] == ["Leela Nair", "Jaya Bose"] and [(s["id"], s["name"], s["role"]) for s in lake["staff"]] == [
        ("lake-manager", "Farah Khan", "manager"), ("lake-parts", "Mitali Sen", "parts")]
    assert len(main["technicians"]) == 10 and len(lake["technicians"]) == 6
    assert not {t["id"] for t in main["technicians"]} & {t["id"] for t in lake["technicians"]}
    a, b = get("/api/day", MANAGER), get("/api/day", L_MANAGER)
    assert [o["id"] for o in a["orders"]] == [f"RO-{1001 + i}" for i in range(40)]
    assert [o["id"] for o in b["orders"]] == [f"RO-{2001 + i}" for i in range(24)]
    assert [x["kind"] for x in b["bays"]] == ["lift"] * 4 + ["flat"] * 2 and len(a["bays"]) == 10
    assert {o["technician"] for o in b["orders"]} <= {t["id"] for t in lake["technicians"]}
    assert not {o["customer"] for o in a["orders"]} & {o["customer"] for o in b["orders"]}, "each shop has its own customers"
    assert get("/api/job-types", MANAGER) == get("/api/job-types", L_MANAGER), "one catalogue of jobs"
    assert [p["part_id"] for p in get("/api/stock", PARTS)["parts"]] == [p["part_id"] for p in get("/api/stock", L_PARTS)["parts"]]
    assert get("/api/log", L_MANAGER)[-1]["detail"]["orders"] == 24


def test_a_change_in_one_shop_leaves_the_other_alone():
    fresh()
    lake = all_of(L_MANAGER, L_PARTS)
    post("/api/shortages", POOJA, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    post("/api/stock/count", PARTS, {"part_id": "OIL-FLT", "on_hand": 1})
    post("/api/orders", MANAGER, {"customer": "Asha Thomas", "vehicle": "2021 Toyota Camry", "job_code": "OIL", "promise_min": 600})
    post("/api/clock", MANAGER, {"now_min": 200})
    assert all_of(L_MANAGER, L_PARTS) == lake, "Lakeside is as it was"
    main = all_of(MANAGER, PARTS)
    post("/api/shortages", ASHA, STALL)
    post("/api/stock/count", L_PARTS, {"part_id": "OIL-FLT", "on_hand": 9})
    post("/api/notes", ASHA, {"text": "2014 the lift in bay 1 is slow"})
    assert all_of(MANAGER, PARTS) == main, "Main Street is as it was"
    assert any(p["reported_missing"] for o in get("/api/day", L_MANAGER)["orders"] if o["id"] == "RO-2014" for p in o["parts"])


def test_a_person_of_one_shop_is_refused_in_the_other():
    fresh()
    before = all_of(MANAGER, PARTS), all_of(L_MANAGER, L_PARTS)
    main_manager, main_parts = {**MANAGER, "X-Person": "manager"}, {**PARTS, "X-Person": "parts"}
    for who in (POOJA, main_manager, main_parts):  # Main Street's people asking for Lakeside
        there = {**who, **LAKE}
        for path in ("/api/day", "/api/roles", "/api/feed", "/api/intake/info"):
            assert NOT_HERE in get(path, there, status=403)["detail"], (path, who)
        for path, body in (("/api/shortages", STALL), ("/api/reset", None), ("/api/clock", {"now_min": 300}),
                           ("/api/notes", {"text": "hello"}), ("/api/stock/count", {"part_id": "OIL-FLT", "on_hand": 0}),
                           ("/api/intake", {"text": "2014 no gasket kit"}), ("/api/stalls", STALL)):
            assert NOT_HERE in post(path, there, body, status=403)["detail"], (path, who)
    for who in (ASHA, L_MANAGER, L_PARTS):  # Lakeside's people asking for Main Street
        here = {k: v for k, v in who.items() if k != "X-Shop"}
        assert NOT_HERE in get("/api/day", here, status=403)["detail"]
        assert NOT_HERE in post("/api/shortages", here, {"ro_id": "RO-1013", "part_id": "WTR-GSK"}, status=403)["detail"]
        assert NOT_HERE in get("/api/day", {**here, "X-Shop": "main"}, status=403)["detail"]
    # A person of the shop cannot borrow another role's name either.
    assert get("/api/day", {**LAKE, "X-Role": "manager", "X-Person": "lake-parts"}, status=403)
    assert get("/api/log", {**LAKE, "X-Role": "manager", "X-Person": "Asha"}, status=403)
    assert (all_of(MANAGER, PARTS), all_of(L_MANAGER, L_PARTS)) == before, "nothing a refused request asked for happened"


def test_which_shop_a_request_is_for():
    fresh()
    assert get("/api/day", MANAGER)["orders"][0]["id"] == "RO-1001", "no shop named is Main Street"
    assert get("/api/day", {**MANAGER, "X-Shop": "main"}) == get("/api/day", MANAGER)
    assert get("/api/day", {**MANAGER, "X-Person": "manager"}) == get("/api/day", MANAGER)
    for path in ("/api/day", "/api/people", "/api/shops"):
        assert client.get(path, headers={**MANAGER, "X-Shop": "nope"}).status_code == 400, path
    for role in ("manager", "parts"):
        get("/api/day", {**LAKE, "X-Role": role}, status=401)  # Lakeside's desk says who it is
    get("/api/day", {**LAKE, "X-Role": "technician"}, status=401)
    get("/api/day", {**LAKE, "X-Role": "technician", "X-Person": "Nobody"}, status=401)
    assert get("/api/day", ASHA)["orders"] and all(o["technician"] == "Asha" for o in get("/api/day", ASHA)["orders"])


def test_reset_is_for_one_shop():
    fresh()
    post("/api/clock", MANAGER, {"now_min": 240})
    post("/api/clock", L_MANAGER, {"now_min": 300})
    post("/api/shortages", ASHA, STALL)
    post("/api/reset", L_MANAGER)
    lake = get("/api/day", L_MANAGER)
    assert lake["now_min"] == 150 and len(lake["orders"]) == 24 and not any(p["reported_missing"] for o in lake["orders"] for p in o["parts"])
    assert get("/api/day", MANAGER)["now_min"] == 240, "Main Street keeps its day"
    post("/api/reset", MANAGER)
    post("/api/clock", L_MANAGER, {"now_min": 310})
    assert (get("/api/day", MANAGER)["now_min"], get("/api/day", L_MANAGER)["now_min"]) == (150, 310)


class StandInStore:
    """Takes the place of the private storage in tests. Saved versions can be read back, never overwritten."""

    def __init__(self):
        self.blobs = {}

    def put(self, key, data):
        if key in self.blobs:
            raise days.StoreConflict(key)
        self.blobs[key] = bytes(data)

    def get(self, key):
        return self.blobs.get(key)


@pytest.fixture
def store():
    stand_in = StandInStore()
    days.forget_local()
    days.store = stand_in
    yield stand_in
    days.store = None
    days.forget_local()


def test_both_shops_live_in_one_visitors_day(store):
    day = "ab" * 16

    def at(who, v=None):
        return {**who, "X-Demo-Day": day, **({"X-Day-Version": str(v)} if v is not None else {})}

    version = lambda r: int(r.headers["X-Day-Version"])
    m1 = version(client.post("/api/reset", headers=at(MANAGER)))
    l1 = version(client.post("/api/reset", headers=at(L_MANAGER)))
    m2 = version(client.post("/api/clock", json={"now_min": 200}, headers=at(MANAGER, m1)))
    l2 = version(client.post("/api/clock", json={"now_min": 320}, headers=at(L_MANAGER, l1)))
    l3 = version(client.post("/api/shortages", json=STALL, headers=at(ASHA, l2)))
    assert (m2, l3) == (m1 + 1, l1 + 2), "each shop counts its own versions"
    keys = sorted(store.blobs)
    assert len(keys) == len(set(keys)) == 5 and sum("lake" in k for k in keys) == 3, keys
    days.forget_local()  # a new server copy
    main = client.get("/api/day", headers=at(MANAGER, m2)).json()
    lake = client.get("/api/day", headers=at(L_MANAGER, l3)).json()
    assert (main["now_min"], len(main["orders"]), lake["now_min"], len(lake["orders"])) == (200, 40, 320, 24)
    assert any(p["reported_missing"] for o in lake["orders"] for p in o["parts"]) and not any(p["reported_missing"] for o in main["orders"] for p in o["parts"])
    assert client.get("/api/day", headers=at({**POOJA, **LAKE}, l3)).status_code == 403


def test_lakesides_day_is_sound():
    fresh()
    day = get("/api/day", L_MANAGER)
    assert booked_twice(day) == []
    needs = {t["code"]: t for t in get("/api/job-types", L_MANAGER)}
    skills = {t["id"]: t["skills"] for t in day["technicians"]}
    kinds = {b["id"]: b["kind"] for b in day["bays"]}
    from backend.seed import JOB_TYPES
    ask = {code: (skill, bay_kinds) for code, _d, _m, skill, bay_kinds, _kit, _w in JOB_TYPES}
    by_name = {t["description"]: code for code, t in needs.items()}
    for o in day["orders"]:
        skill, bay_kinds = ask[by_name[o["description"]]]
        assert skill in skills[o["technician"]] and kinds[o["bay"]] in bay_kinds, o["id"]
        assert 0 <= o["start_min"] < o["end_min"] <= 600 and o["customer"]
    # RO-2006 was due to start at 09:30 with no belt tensioner on any shelf: it waits, and can no longer make 12:15 (spec 152).
    assert day["summary"]["promises_at_risk"] == 1 and {o["id"] for o in day["orders"] if o["status"] == "waiting_for_part"} == {"RO-2006"}
    late = next(o for o in get("/api/today", L_MANAGER)["watch"] if o["ro_id"] == "RO-2006")
    assert late["state"] == "late" and late["promise_min"] == 255
    assert late["why"] == "Waiting for the belt tensioner since its planned start at 09:30. Promised ready at 12:15."
    job = next(o for o in day["orders"] if o["id"] == "RO-2014")
    assert job["status"] == "scheduled" and job["start_min"] > day["now_min"], "the stall is still ahead"
    assert next(p for p in get("/api/stock", L_PARTS)["parts"] if p["part_id"] == "WTR-GSK")["on_hand"] == 0


def test_the_shipped_lakeside_day_is_a_fresh_seed(tmp_path):
    shipped = os.path.join(ROOT, "backend", "demo_day_lake.sqlite")
    assert os.path.exists(shipped), "a seeded Lakeside day ships with the code"
    copy = tmp_path / "shipped.db"
    shutil.copyfile(shipped, copy)
    made = db.connect(str(tmp_path / "fresh.db"))
    seed.build(made, shop="lake")
    assert repo.day(db.connect(str(copy))) == repo.day(made), "regenerate it with: python -m backend.seed --ship"


def test_a_stall_is_planned_in_lakeside():
    fresh()
    main = get("/api/day", MANAGER)
    post("/api/shortages", ASHA, STALL)
    post("/api/shortages/review", L_PARTS, {**STALL, "answer": "different_quote"})  # the parts counter passes it on (spec 150)
    proposal = post("/api/stalls", L_MANAGER, STALL)
    assert proposal["ro_id"] == "RO-2014" and proposal["options"]
    chosen = proposal["options"][0]
    post(f"/api/proposals/{proposal['id']}/approve", L_MANAGER, {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    day = get("/api/day", L_MANAGER)
    assert booked_twice(day) == [] and len(day["orders"]) == 24
    assert get("/api/log", L_MANAGER)[0]["detail"].get("by", "Farah Khan") == "Farah Khan"
    assert get("/api/day", MANAGER) == main
