"""Checks on the service manager's Technicians page (spec 136). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402
from supplier_events import supplier_event  # noqa: E402

from backend import app as app_module  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}


def post(path, body=None):
    if path.startswith(("/api/late/", "/api/requests/")):  # a reply about an ordered part names which order
        r = supplier_event(client, path, body)
    else:
        r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def get(path, **params):
    r = client.get(path, params=params or None)
    assert r.status_code == 200, r.text
    return r.json()


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    return chosen


def unchanged_by(ask):
    before = (get("/api/day"), get("/api/log"), get("/api/precheck"), get("/api/roles"))
    ask()
    ask()
    return (get("/api/day"), get("/api/log"), get("/api/precheck"), get("/api/roles")) == before


def technicians():
    return get("/api/technicians")


def one(who, t=None):
    return next(x for x in (t or technicians())["technicians"] if x["id"] == who)


def test_every_technician_once():
    day = post("/api/reset")["day"]
    t = technicians()
    assert [(x["id"], x["name"], x["skills"]) for x in t["technicians"]] == [(d["id"], d["name"], d["skills"]) for d in day["technicians"]]
    assert len(t["technicians"]) == 10 and all(" " in x["name"] for x in t["technicians"]), "full names (spec 129)"
    assert sum(t["counts"].values()) == 10
    for state in ("working", "waiting_for_part", "free"):
        assert t["counts"][state] == sum(x["state"] == state for x in t["technicians"])
    assert (t["now_min"], t["closes_min"]) == (day["now_min"], day["horizon_min"])


def test_who_is_working_now():
    day = post("/api/reset")["day"]
    t = technicians()
    orders = {o["id"]: o for o in day["orders"]}
    assert t["counts"]["working"] == day["summary"]["in_progress"] == 6 and t["counts"]["waiting_for_part"] == 0
    for x in t["technicians"]:
        if x["state"] == "working":
            o = orders[x["current"]["ro_id"]]
            assert (o["technician"], o["status"]) == (x["id"], "in_progress")
            assert (x["current"]["until_min"], x["current"]["bay"], x["current"]["description"]) == (o["end_min"], o["bay"], o["description"])
        else:
            assert x["state"] == "free" and x["current"] is None
    pooja = one("Pooja", t)
    assert pooja["state"] == "free" and (pooja["next"]["ro_id"], pooja["next"]["start_min"]) == ("RO-1013", 150), "a job that starts this minute is next, not under way"
    working = one("Tara", t)
    assert working["next"]["start_min"] >= working["current"]["until_min"]


def test_a_day_adds_up():
    day = post("/api/reset")["day"]
    kind = {"done": "done", "in_progress": "working", "scheduled": "to_come"}
    for x in technicians()["technicians"]:
        mine = sorted((o for o in day["orders"] if o["technician"] == x["id"]), key=lambda o: o["start_min"])
        blocks = x["blocks"]
        assert [(b["ro_id"], b["start_min"], b["end_min"], b["bay"], b["description"]) for b in blocks] == \
            [(o["id"], o["start_min"], o["end_min"], o["bay"], o["description"]) for o in mine], x["id"]
        assert [b["kind"] for b in blocks] == [kind[o["status"]] for o in mine]
        assert all(a["end_min"] <= b["start_min"] for a, b in zip(blocks, blocks[1:])), "no two blocks overlap"
        assert x["booked_min"] == sum(b["end_min"] - b["start_min"] for b in blocks) == sum(o["minutes"] for o in mine)
        assert (x["jobs_total"], x["jobs_done"]) == (len(mine), sum(o["status"] == "done" for o in mine))
        assert x["late"] == 0 and not any(b["late"] for b in blocks)


def test_free_time_is_what_is_left():
    post("/api/reset")
    t = technicians()
    now, closes = t["now_min"], t["closes_min"]
    for x in t["technicians"]:
        busy = sum(max(0, min(b["end_min"], closes) - max(b["start_min"], now)) for b in x["blocks"])
        assert x["free_min"] == closes - now - busy and 0 <= x["free_min"] <= closes - now, x["id"]
    post("/api/clock", {"now_min": 540})  # 17:00: an hour before closing, nearly everything is done
    t = technicians()
    assert all(x["free_min"] <= 60 for x in t["technicians"]) and any(x["free_min"] == 60 for x in t["technicians"])


def test_a_stalled_technician():
    post("/api/reset")
    post("/api/clock", {"now_min": 180})  # 11:00: Pooja has RO-1013 taken apart in Bay 7
    assert one("Pooja")["state"] == "waiting_for_part", "no kit on any shelf: she is not working on it (spec 152)"
    post("/api/shortages", GASKET)
    t = technicians()
    pooja = one("Pooja", t)
    assert pooja["state"] == "waiting_for_part" and pooja["current"]["ro_id"] == "RO-1013"
    assert next(b for b in pooja["blocks"] if b["ro_id"] == "RO-1013")["kind"] == "waiting_for_part"
    assert t["counts"]["waiting_for_part"] == 2 and sum(t["counts"].values()) == 10

    chosen = approve(post("/api/stalls", GASKET))  # the plan holds the car in its bay until the part is here
    rest = chosen["stalled_job"]
    t = technicians()
    pooja = one("Pooja", t)
    did = next(b for b in pooja["blocks"] if b["ro_id"] == "RO-1013")
    assert (did["kind"], did["start_min"], did["end_min"]) == ("done", 150, 180), "the work she did before it stopped stays hers"
    assert pooja["state"] == "free", "a car waiting in its bay takes no technician's time"
    goes_on = next(b for b in one(rest["technician"], t)["blocks"] if b["ro_id"] == "RO-1013" and b["kind"] == "to_come")
    assert (goes_on["start_min"], goes_on["end_min"]) == (rest["start_min"], rest["end_min"])
    assert t["counts"]["waiting_for_part"] == 1  # Meera, on RO-1007 with no tensioner (spec 152)
    for x in t["technicians"]:
        assert all(a["end_min"] <= b["start_min"] for a, b in zip(x["blocks"], x["blocks"][1:])), x["id"]
        assert x["booked_min"] == sum(b["end_min"] - b["start_min"] for b in x["blocks"])


def test_technicians_changes_nothing():
    post("/api/reset")
    approve(post("/api/stalls", GASKET))
    assert unchanged_by(technicians)
