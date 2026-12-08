"""Checks on what waits on each role and whose turn it is (spec 122). Run:  .venv/bin/python -m pytest -q"""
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
TENSIONER = {"ro_id": "RO-1007", "part_id": "TMG-TNS"}


def post(path, body=None):
    if path.startswith(("/api/late/", "/api/requests/")):  # a reply about an ordered part names which order (Anjali's request ids)
        r = supplier_event(client, path, body)
    else:
        r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def now():
    r = client.get("/api/roles")
    assert r.status_code == 200, r.text
    return r.json()


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    return chosen


def where(r):
    j = r["journey"]
    return j["step"], j.get("owner"), j.get("ro_id"), j.get("part_id")


def test_the_fresh_day_starts_with_the_technicians():
    post("/api/reset")
    r = now()
    assert r["now_min"] == 150
    assert where(r) == (1, "technician", "RO-1013", "WTR-GSK")
    assert "Pooja" in r["journey"]["says"]
    assert [(i["kind"], i["ro_id"], i["part_id"], i["technician"]) for i in r["todo"]["technician"]] == [
        ("report", "RO-1013", "WTR-GSK", "Pooja"), ("report", "RO-1007", "TMG-TNS", "Meera")]
    assert r["todo"]["manager"] == []
    assert [(i["kind"], i["count"], round(i["cost"])) for i in r["todo"]["parts"]] == [("order_ahead", 3, 45)]
    assert [i["ro_id"] for i in r["later"]] == ["RO-1013", "RO-1007"], "the manager sees what the technicians have not reported yet"
    assert all(i["text"] for items in (*r["todo"].values(), r["later"]) for i in items), "every item says what it is in a sentence"


def test_a_report_hands_the_turn_to_the_manager():
    post("/api/reset")
    proposal = post("/api/stalls", VENDOR)
    r = now()
    assert where(r) == (2, "manager", "RO-1013", "WTR-GSK")
    assert [(i["kind"], i["ro_id"], i["proposal_id"]) for i in r["todo"]["manager"]] == [("decide", "RO-1013", proposal["id"])]
    assert [i["ro_id"] for i in r["todo"]["technician"]] == ["RO-1007"], "the reported part is off Pooja's list"


def test_an_approved_plan_hands_the_turn_to_the_parts_counter():
    post("/api/reset")
    chosen = approve(post("/api/stalls", VENDOR))
    r = now()
    assert where(r) == (3, "parts", "RO-1013", "WTR-GSK")
    assert chosen["source_name"] in r["journey"]["says"]
    gasket = [i for i in r["todo"]["parts"] if i["ro_id"] == "RO-1013"]
    assert len(gasket) == 1 and gasket[0]["kind"] in ("confirm", "chase") and gasket[0]["source_name"] == chosen["source_name"]
    assert [i["kind"] for i in r["todo"]["manager"]] == ["tell_customer"], "no decision is left; the customer of the late car is to be told (spec 125)"


def test_the_strip_moves_on_when_the_part_is_here():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    r = now()
    assert where(r) == (1, "technician", "RO-1007", "TMG-TNS"), "the next stall nobody has reported"
    assert not [i for i in r["todo"]["parts"] if i["ro_id"] == "RO-1013"], "a part that is here is nobody's to-do"
    approve(post("/api/stalls", TENSIONER))
    post("/api/requests/answer", {**TENSIONER, "answer": "received"})
    r = now()
    assert where(r) == (4, "technician", "RO-1007", "TMG-TNS")
    assert "Meera" in r["journey"]["says"]


def test_a_part_to_chase_comes_first():
    post("/api/reset")
    post("/api/precheck/order")
    post("/api/clock", {"now_min": 240})
    items = now()["todo"]["parts"]
    kinds = [i["kind"] for i in items]
    assert kinds and kinds[0] == "chase", kinds
    assert kinds == sorted(kinds, key=lambda k: k != "chase"), "every chase comes before the rest"
    assert "order_ahead" not in kinds, "nothing is left to order ahead"
    chase = items[0]
    assert chase["chase"] in ("no_answer", "not_here") and chase["source_name"] in chase["text"]


def test_a_dismissed_decision_stays_with_the_manager():
    post("/api/reset")
    proposal = post("/api/stalls", VENDOR)
    post(f"/api/proposals/{proposal['id']}/dismiss")
    r = now()
    assert [(i["kind"], i["ro_id"]) for i in r["todo"]["manager"]] == [("redecide", "RO-1013")]
    assert "RO-1013" not in [i["ro_id"] for i in r["todo"]["technician"]], "it was reported: not the technician's again"
    assert where(r) == (1, "technician", "RO-1007", "TMG-TNS"), "Meera's unreported part comes before a decision that can wait"


def test_the_30_minute_line_between_technician_and_manager(monkeypatch):
    from backend import roles
    post("/api/reset")
    monkeypatch.setattr(roles, "NEAR_MIN", 10)  # RO-1013 starts now, RO-1007 in 15 minutes
    r = now()
    assert [i["ro_id"] for i in r["todo"]["technician"]] == ["RO-1013"]
    assert [(i["kind"], i["ro_id"]) for i in r["todo"]["manager"]] == [("plan_ahead", "RO-1007")]
    assert [i["ro_id"] for i in r["later"]] == ["RO-1013"], "only what waits for a technician's report"
    monkeypatch.setattr(roles, "NEAR_MIN", 30)
    assert [i["ro_id"] for i in now()["todo"]["technician"]] == ["RO-1013", "RO-1007"]


def test_reading_what_waits_changes_nothing():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    before = (client.get("/api/day").json(), client.get("/api/log").json(), client.get("/api/precheck").json())
    for _ in range(3):
        now()
    assert (client.get("/api/day").json(), client.get("/api/log").json(), client.get("/api/precheck").json()) == before
