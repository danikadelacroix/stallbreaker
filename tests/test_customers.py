"""Checks on the service manager's Customers page (spec 135). Run:  .venv/bin/python -m pytest -q"""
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
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)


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


def customers():
    return get("/api/customers")


def row(ro_id):
    return next(c for c in customers()["customers"] if c["ro_id"] == ro_id)


def in_order(rows):
    """Spec 135 rule 7: to tell, then the other late cars, then by promised time."""
    key = lambda c: (0 if c["tell"] == "to_tell" else 1 if c["late_min"] > 0 else 2, c["promise_min"], c["ro_id"])
    return rows == sorted(rows, key=key)


def test_every_customer_is_listed_once():
    day = post("/api/reset")["day"]
    c = customers()
    assert sorted(x["ro_id"] for x in c["customers"]) == [o["id"] for o in day["orders"]] and len(c["customers"]) == 40
    names = {o["id"]: o["customer"] for o in day["orders"]}
    assert all(x["customer"] and x["customer"] == names[x["ro_id"]] for x in c["customers"])
    n = c["counts"]
    assert n["total"] == 40 and n["ready"] + n["waiting"] == 40
    assert (n["late"], n["to_tell"], n["told"]) == (0, 0, 0), "the morning plan keeps every promise, so nobody is to tell"
    assert all(x["tell"] is None and x["message"] is None and x["late_min"] == 0 for x in c["customers"])
    assert c["now_min"] == day["now_min"]


def test_the_car_follows_the_job():
    day = post("/api/reset")["day"]
    car = {"done": "ready", "in_progress": "in_bay", "waiting_for_part": "waiting_for_part", "scheduled": "not_started", "unplanned": "not_planned"}
    by_id = {x["ro_id"]: x for x in customers()["customers"]}
    for o in day["orders"]:
        x = by_id[o["id"]]
        assert x["car"] == car[o["status"]], o["id"]
        assert (x["ready_min"], x["promise_min"], x["technician"], x["bay"], x["start_min"]) == (o["end_min"], o["promise_min"], o["technician"], o["bay"], o["start_min"])
    assert customers()["counts"]["ready"] == day["summary"]["done"]
    post("/api/clock", {"now_min": 180})  # 11:00: RO-1013 is under way when its gasket kit is found missing
    post("/api/shortages", GASKET)
    assert row("RO-1013")["car"] == "waiting_for_part"


def test_a_late_car_is_to_tell():
    post("/api/reset")
    chosen = approve(post("/api/stalls", VENDOR))
    late = next(o for o in chosen["late_orders"] if o["ro_id"] == "RO-1013")
    asked = next(i for i in get("/api/roles")["todo"]["manager"] if i["kind"] == "tell_customer")
    c = customers()
    first = c["customers"][0]
    assert (first["ro_id"], first["tell"]) == ("RO-1013", "to_tell"), "the customer to tell is first"
    assert first["late_min"] == late["end_min"] - late["promise_min"] == 30 and first["ready_min"] == late["end_min"]
    m = first["message"]
    assert m["notice_id"] == asked["notice_id"] and m["text"] == asked["text"], "the message is the one on Schedule"
    assert m["told_min"] is None and m["drafted_min"] == c["now_min"] and m["written_by"] == "fixed wording"
    assert (c["counts"]["late"], c["counts"]["to_tell"], c["counts"]["told"]) == (1, 1, 0)
    assert [x["ro_id"] for x in c["customers"] if x["tell"]] == ["RO-1013"], "nobody else is to tell"


def test_told_is_told_everywhere():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    notice = row("RO-1013")["message"]["notice_id"]
    post(f"/api/notices/{notice}/done")
    c = customers()
    told = row("RO-1013")
    assert told["tell"] == "told" and told["message"]["told_min"] == c["now_min"] and told["late_min"] == 30
    assert (c["counts"]["to_tell"], c["counts"]["told"], c["counts"]["late"]) == (0, 1, 1)
    assert not [i for i in get("/api/roles")["todo"]["manager"] if i["kind"] == "tell_customer"], "Schedule no longer asks"


def test_the_order_of_the_list():
    post("/api/reset")
    assert in_order(customers()["customers"])
    approve(post("/api/stalls", VENDOR))
    rows = customers()["customers"]
    assert in_order(rows) and rows[0]["ro_id"] == "RO-1013"
    post(f"/api/notices/{rows[0]['message']['notice_id']}/done")
    rows = customers()["customers"]
    assert in_order(rows) and rows[0]["ro_id"] == "RO-1013", "a late car that was told still comes before the cars on time"
    assert [x["promise_min"] for x in rows[1:]] == sorted(x["promise_min"] for x in rows[1:])


def test_customers_changes_nothing():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    assert unchanged_by(customers)
