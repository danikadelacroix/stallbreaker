"""Checks on the parts stock page (spec 133). Run:  .venv/bin/python -m pytest -q"""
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

from backend import sourcing  # noqa: E402

RANK = {"short": 0, "on_order": 1, "enough": 2}


def stock():
    return get("/api/stock")


def by_id(s):
    return {p["part_id"]: p for p in s["parts"]}


def test_every_part_is_listed_once_in_order():
    post("/api/reset")
    s = stock()
    ids = [p["part_id"] for p in s["parts"]]
    assert len(ids) == 15 == len(set(ids))
    assert s["parts"] == sorted(s["parts"], key=lambda p: (RANK[p["status"]], p["name"]))
    assert (s["counted_min"], s["now_min"]) == (150, 150)


def test_short_agrees_with_the_parts_check():
    post("/api/reset")
    parts, flagged = stock()["parts"], get("/api/precheck")["flagged"]
    short = {p["part_id"]: p["short"] for p in parts if p["status"] == "short"}
    assert short == {"WTR-GSK": 1, "TMG-TNS": 2, "BRK-PAD-F": 2}
    assert sum(p["short"] for p in parts) == sum(f["qty"] for f in flagged) == 5
    assert {(j["ro_id"], p["part_id"]) for p in parts for j in p["jobs"] if j["state"] == "short"} == {(f["ro_id"], f["part_id"]) for f in flagged}
    assert all(p["on_order"] == 0 and p["next_arrival_min"] is None for p in parts)


def test_a_reported_part_is_short_and_says_so():
    post("/api/reset")
    post("/api/shortages", GASKET)
    gasket = by_id(stock())["WTR-GSK"]
    assert (gasket["status"], gasket["short"]) == ("short", 1)
    assert [(j["ro_id"], j["state"]) for j in gasket["jobs"]] == [("RO-1013", "reported")]


def test_ordering_ahead_shows_on_order():
    post("/api/reset")
    before = by_id(stock())
    post("/api/precheck/order")
    after = by_id(stock())
    pads, tensioner = after["BRK-PAD-F"], after["TMG-TNS"]
    assert (pads["status"], pads["on_order"], pads["short"], pads["next_arrival_min"]) == ("on_order", 2, 0, 260)
    assert (tensioner["status"], tensioner["on_order"], tensioner["short"], tensioner["next_arrival_min"]) == ("short", 1, 1, 190)  # RO-1007 still has none
    held = lambda parts, part, store: next(x for x in parts[part]["stores"] if x["id"] == store)["on_hand"]
    assert held(after, "BRK-PAD-F", "east") == held(before, "BRK-PAD-F", "east") - 2
    assert held(after, "TMG-TNS", "north") == held(before, "TMG-TNS", "north") - 1
    job = next(j for j in tensioner["jobs"] if j["ro_id"] == "RO-1017")
    assert (job["state"], job["source_name"], job["arrives_min"]) == ("on_order", "Sister store North", 190)
    post("/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "received"})
    tensioner = by_id(stock())["TMG-TNS"]
    assert tensioner["on_order"] == 0 and next(j for j in tensioner["jobs"] if j["ro_id"] == "RO-1017")["state"] == "received"


def test_lending_follows_the_risk_rule():
    post("/api/reset")
    conn = app_module.conn()
    for p in stock()["parts"]:
        rule = {c["id"]: c for c in sourcing.candidates(conn, p["part_id"], 1) if c["kind"] == "sister_store"}
        assert [s["id"] for s in p["stores"]] == ["north", "east"]
        for s in p["stores"]:
            c = rule[s["id"]]
            assert (s["name"], s["on_hand"], s["can_lend"], s["safe"], s["risk"], s["basis"]) == (
                c["name"], c["on_hand"], c["available"], c["available"] and c["safe"], c["risk"], c["risk_basis"])


def test_a_parts_jobs_add_up():
    post("/api/reset")
    post("/api/precheck/order")
    day = get("/api/day")
    for p in stock()["parts"]:
        needs = {o["id"]: (q["qty"], o["start_min"]) for o in day["orders"] if o["status"] != "done" for q in o["parts"] if q["part_id"] == p["part_id"]}
        assert {j["ro_id"]: (j["qty"], j["start_min"]) for j in p["jobs"]} == needs
        assert p["needed"] == sum(qty for qty, _ in needs.values())
        assert [j["start_min"] for j in p["jobs"]] == sorted(j["start_min"] for j in p["jobs"])
        assert 0 <= p["spare"] <= p["on_hand"]
        assert all(j["state"] in ("on_shelf", "short", "reported", "on_order", "received") for j in p["jobs"])


def test_stock_changes_nothing():
    post("/api/reset")
    assert unchanged_by(stock)
