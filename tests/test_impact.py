"""Checks on what re-planning saved today (spec 137). Run:  .venv/bin/python -m pytest -q"""
import json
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
TENSIONER = {"ro_id": "RO-1007", "part_id": "TMG-TNS"}
NOTHING = {"plans": 0, "measured": 0, "promises_kept": 0, "late_minutes_avoided": 0, "parts_spend": 0, "extra_spend": 0, "each": []}


def saved():
    return get("/api/today")["replanning"]


def against(proposal, chosen):
    """Spec 137 rule 2, from the card: what the plan saves against waiting for the part."""
    wait = proposal["no_replan"]
    return {"promises_kept": wait["missed_promises"] - chosen["missed_promises"], "late_minutes_avoided": wait["late_minutes"] - chosen["late_minutes"],
            "cost": chosen["cost"], "extra_cost": chosen["cost"] - wait["cost"]}


def test_nothing_to_show_in_the_morning():
    post("/api/reset")
    assert saved() == NOTHING


def test_one_plan():
    post("/api/reset")
    p = post("/api/stalls", VENDOR)
    chosen = approve(p)
    s = saved()
    assert (s["plans"], s["measured"]) == (1, 1)
    assert (s["promises_kept"], s["late_minutes_avoided"], s["parts_spend"]) == (1, 345, 85)
    want = against(p, chosen)
    assert (s["promises_kept"], s["late_minutes_avoided"], s["parts_spend"], s["extra_spend"]) == \
        (want["promises_kept"], want["late_minutes_avoided"], want["cost"], want["extra_cost"]), "the figures are the card's own"
    one = s["each"][0]
    assert {k: one[k] for k in want} == want
    assert (one["ro_id"], one["source"], one["waited_for"], one["waited_until_min"]) == ("RO-1013", "Local vendor", "OEM depot", p["no_replan"]["arrives_min"])
    entry = next(e for e in get("/api/log") if e["kind"] == "stall_resolved")
    assert one["log_id"] == entry["id"] and one["at_min"] == entry["at_min"]
    assert entry["detail"]["late_minutes"] == chosen["late_minutes"] == 30
    assert entry["detail"]["if_nobody_replans"] == {"source": "OEM depot", "arrives_min": p["no_replan"]["arrives_min"], "cost": p["no_replan"]["cost"],
                                                    "missed_promises": 2, "late_minutes": 375}


def test_two_plans_add_up():
    post("/api/reset")
    p1 = post("/api/stalls", VENDOR)
    first = against(p1, approve(p1))
    p2 = post("/api/stalls", TENSIONER)
    second = against(p2, approve(p2))
    s = saved()
    assert (s["plans"], s["measured"]) == (2, 2) and [e["ro_id"] for e in s["each"]] == ["RO-1013", "RO-1007"], "oldest first"
    assert s["promises_kept"] == first["promises_kept"] + second["promises_kept"]
    assert s["late_minutes_avoided"] == first["late_minutes_avoided"] + second["late_minutes_avoided"]
    assert s["parts_spend"] == first["cost"] + second["cost"] and s["extra_spend"] == first["extra_cost"] + second["extra_cost"]
    assert {k: s["each"][1][k] for k in second} == second


def test_an_older_plan_is_not_measured():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    conn = app_module.conn()  # put the log entry back to how plans were logged before this spec
    row = conn.execute("SELECT id, detail FROM audit_log WHERE kind = 'stall_resolved'").fetchone()
    detail = json.loads(row["detail"])
    del detail["if_nobody_replans"], detail["late_minutes"]
    conn.execute("UPDATE audit_log SET detail = ? WHERE id = ?", (json.dumps(detail), row["id"]))
    conn.commit()
    assert saved() == {**NOTHING, "plans": 1}


def test_ordering_ahead_is_not_a_plan():
    post("/api/reset")
    post("/api/precheck/order")
    assert saved() == NOTHING
    assert get("/api/today")["parts_spend"] == 45, "the parts ordered ahead are still in the day's spend"


def test_impact_changes_nothing():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    assert unchanged_by(saved)
