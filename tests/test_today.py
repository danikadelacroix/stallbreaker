"""Checks on the service manager's Today page (spec 132). Run:  .venv/bin/python -m pytest -q"""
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


def today():
    return get("/api/today")


def group(order):
    """Spec 132 rule 3, from the day as the other screens see it."""
    if order["late"]:
        return "late"
    waiting = any(p["shortfall"] or p["reported_missing"] or (p["request"] or {}).get("chase") for p in order["parts"])
    return "at_risk" if waiting and order["status"] != "done" else "on_time"


def test_the_morning_numbers():
    post("/api/reset")
    t, day = today(), get("/api/day")
    assert t["now_min"] == 150
    assert t["promises"] == {"total": 40, "on_time": 35, "at_risk": 5, "late": 0}
    assert t["work"] == {"done": 13, "in_progress": 6, "waiting_for_part": 0, "to_start": 21}
    assert sum(t["work"].values()) == day["summary"]["orders"] == 40


def test_at_risk_follows_what_is_ordered_and_planned():
    post("/api/reset")
    post("/api/precheck/order")  # three of the five short jobs get their part ordered
    assert today()["promises"] == {"total": 40, "on_time": 38, "at_risk": 2, "late": 0}
    approve(post("/api/stalls", GASKET))  # RO-1013 gets a plan that finishes after its promise
    assert today()["promises"] == {"total": 40, "on_time": 38, "at_risk": 1, "late": 1}


def test_bays_now():
    post("/api/reset")
    t, day = today(), get("/api/day")
    bays = {b["name"]: b for b in t["bays"]}
    assert list(bays) == [f"Bay {n}" for n in range(1, 11)]
    working = {name for name, b in bays.items() if b["state"] == "working"}
    assert working == {"Bay 1", "Bay 2", "Bay 3", "Bay 6", "Bay 8", "Bay 9"} and len(working) == t["work"]["in_progress"]
    orders = {o["id"]: o for o in day["orders"]}
    for name in working:
        b, o = bays[name], orders[bays[name]["ro_id"]]
        assert (o["status"], o["bay"], o["technician"], o["end_min"], o["description"]) == ("in_progress", name, b["technician"], b["until_min"], b["description"])
    free = bays["Bay 7"]  # RO-1013 starts this minute, so its car is not in the bay yet
    assert (free["state"], free["ro_id"], free["next"]) == ("free", None, {"ro_id": "RO-1013", "start_min": 150})
    assert all(b["state"] in ("working", "waiting_for_part", "free") for b in t["bays"])


def test_a_stalled_car_holds_its_bay():
    post("/api/reset")
    post("/api/clock", {"now_min": 180})  # 11:00: RO-1013 has been taken apart in Bay 7
    chosen = approve(post("/api/stalls", GASKET))
    t = today()
    bay = next(b for b in t["bays"] if b["name"] == "Bay 7")
    assert (bay["state"], bay["ro_id"], bay["technician"], bay["until_min"]) == ("waiting_for_part", "RO-1013", "Pooja", chosen["stalled_job"]["start_min"])
    assert t["work"]["waiting_for_part"] == 2 and sum(t["work"].values()) == 40  # RO-1007 has no tensioner either (spec 152)


def test_parts_on_the_way():
    post("/api/reset")
    t = today()
    assert t["parts_on_the_way"] == [] and t["parts_spend"] == 0
    post("/api/precheck/order")
    t = today()
    assert [(w["ro_id"], w["part_name"], w["source_name"], w["arrives_min"], w["state"], w["chase"]) for w in t["parts_on_the_way"]] == [
        ("RO-1017", "Belt tensioner", "Sister store North", 190, "requested", None),
        ("RO-1035", "Front brake pad set", "Sister store East", 260, "requested", None),
        ("RO-1040", "Front brake pad set", "Sister store East", 260, "requested", None)]
    assert t["parts_spend"] == 45
    post("/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "received"})
    assert [w["ro_id"] for w in today()["parts_on_the_way"]] == ["RO-1035", "RO-1040"]  # what is here is no longer on the way


def test_promised_next():
    post("/api/reset")
    t, orders = today(), {o["id"]: o for o in get("/api/day")["orders"]}
    due = t["due_next"]
    assert len(due) == 6
    assert [d["promise_min"] for d in due] == sorted(d["promise_min"] for d in due)
    still_open = sorted((o["promise_min"], o["id"]) for o in orders.values() if o["status"] != "done")[:6]
    assert [(d["promise_min"], d["ro_id"]) for d in due] == still_open
    for d in due:
        o = orders[d["ro_id"]]
        assert (d["customer"], d["vehicle"], d["description"], d["end_min"]) == (o["customer"], o["vehicle"], o["description"], o["end_min"])
        assert d["state"] == group(o)


def test_the_groups_match_the_rule_through_a_stall():
    post("/api/reset")
    post("/api/precheck/order")
    approve(post("/api/stalls", GASKET))
    orders = get("/api/day")["orders"]
    counted = {g: sum(group(o) == g for o in orders) for g in ("on_time", "at_risk", "late")}
    assert today()["promises"] == {"total": 40, **counted}


def test_today_changes_nothing():
    post("/api/reset")
    assert unchanged_by(today)


def test_the_promises_to_watch_say_why():
    post("/api/reset")
    t = today()
    assert {w["ro_id"] for w in t["watch"]} == {"RO-1007", "RO-1013", "RO-1017", "RO-1035", "RO-1040"}
    assert all(w["state"] == "at_risk" for w in t["watch"])
    assert [w["promise_min"] for w in t["watch"]] == sorted(w["promise_min"] for w in t["watch"])
    assert "water pump gasket kit" in next(w for w in t["watch"] if w["ro_id"] == "RO-1013")["why"]
    post("/api/precheck/order")
    approve(post("/api/stalls", GASKET))
    t, orders = today(), {o["id"]: o for o in get("/api/day")["orders"]}
    assert [(w["ro_id"], w["state"]) for w in t["watch"]] == [("RO-1013", "late"), ("RO-1007", "at_risk")]  # late first
    late = t["watch"][0]
    assert (late["customer"], late["end_min"]) == (orders["RO-1013"]["customer"], orders["RO-1013"]["end_min"]) and "promised" in late["why"]
    assert len(t["watch"]) == t["promises"]["at_risk"] + t["promises"]["late"]
