"""Checks that each role's screen says what is true at every step of a stall (spec 127). Run:  .venv/bin/python -m pytest -q"""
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
from backend import llm  # noqa: E402
from backend.repo import clock  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)


def post(path, body=None):
    if path.startswith(("/api/late/", "/api/requests/")):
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


def order(ro_id):
    return next(o for o in client.get("/api/day").json()["orders"] if o["id"] == ro_id)


def test_a_fresh_report_needs_a_plan_and_a_dismissed_one_says_so():
    post("/api/reset")
    post("/api/shortages", GASKET)
    items = now()["todo"]["manager"]
    assert [(i["kind"], i["ro_id"]) for i in items] == [("reported", "RO-1013")]
    assert "needs a plan" in items[0]["text"] and "dismissed" not in items[0]["text"]
    proposal = post("/api/stalls", VENDOR)
    post(f"/api/proposals/{proposal['id']}/dismiss")
    items = now()["todo"]["manager"]
    assert [(i["kind"], i["ro_id"]) for i in items] == [("redecide", "RO-1013")]
    assert "dismissed" in items[0]["text"]


def test_the_strip_stays_on_the_reported_stall():
    post("/api/reset")
    r = now()
    assert where(r) == (1, "technician", "RO-1013", "WTR-GSK")
    assert r["journey"]["technician"] == "Pooja", "the screen can tell Pooja it is her turn, and nobody else"
    post("/api/shortages", GASKET)
    r = now()
    assert where(r) == (2, "manager", "RO-1013", "WTR-GSK"), "a report waiting for a plan comes before Meera's stall"
    assert r["journey"]["technician"] is None
    approve(post("/api/stalls", VENDOR))
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    r = now()
    assert where(r) == (1, "technician", "RO-1007", "TMG-TNS")
    assert r["journey"]["technician"] == "Meera"


def test_the_manager_reads_what_the_source_said():
    post("/api/reset")
    chosen = approve(post("/api/stalls", VENDOR))
    source = chosen["source_name"]
    said = {}
    for news in ({"cannot_supply": True}, {}, {"arrives_min": chosen["arrives_min"] + 120}):
        proposal = post("/api/late/replan", {**GASKET, **news})
        decide = [i for i in now()["todo"]["manager"] if i["kind"] == "decide"]
        assert len(decide) == 1
        said[proposal["why"]] = decide[0]["text"]
        post(f"/api/proposals/{proposal['id']}/dismiss")
    assert f"{source} cannot supply" in said["cannot_supply"]
    assert f"{source} has not answered" in said["no_answer"]
    assert f"{source} now says {clock(chosen['arrives_min'] + 120)}" in said["new_time"]
    assert not any("is late" in text for text in said.values())


def test_a_late_part_retimes_and_tells_who_it_moves():
    post("/api/reset")
    chosen = approve(post("/api/stalls", VENDOR))
    for i in now()["todo"]["technician"] + now()["todo"]["manager"]:
        if i.get("notice_id"):  # each notice is marked by the person it is for (spec 138)
            who = {"X-Role": "technician", "X-Person": i["technician"]} if i["kind"] == "plan_changed" else None
            assert client.post(f"/api/notices/{i['notice_id']}/done", headers=who).status_code == 200
    before = order("RO-1013")
    late = chosen["arrives_min"] + 30
    post("/api/clock", {"now_min": late})
    r = now()
    assert where(r)[:3] == (3, "parts", "RO-1013")
    assert f"was due {clock(chosen['arrives_min'])} and is not here yet" in r["journey"]["says"]
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    after = order("RO-1013")
    assert after["start_min"] == late and after["end_min"] > before["end_min"], "the job starts when the part came in"
    r = now()
    pooja = [i for i in r["todo"]["technician"] if i["kind"] == "plan_changed" and i["ro_id"] == "RO-1013"]
    assert len(pooja) == 1 and pooja[0]["technician"] == "Pooja"
    assert clock(late) in pooja[0]["text"] and "came in" in pooja[0]["text"]
    tell = [i for i in r["todo"]["manager"] if i["kind"] == "tell_customer" and i["ro_id"] == "RO-1013"]
    assert len(tell) == 1 and clock(after["end_min"]) in tell[0]["text"], "the customer was told the old time and is told again"
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    assert len([i for i in now()["todo"]["technician"] if i["kind"] == "plan_changed"]) == 1, "sending it twice tells nobody twice"


def test_a_model_message_has_no_long_dashes(monkeypatch):
    class StandIn:
        name, problem = "stand-in", None

        def __call__(self, system, user, schema):
            return {"messages": [{"ro_id": "RO-1013", "text": "We’re sorry—your 2020 Ford Explorer (RO-1013) is delayed because a part "
                                  "for the repair has to be brought in. It will now be ready at 14:30, instead of the promised 14:00."}]}

    monkeypatch.setattr(llm, "reader", lambda: StandIn())
    post("/api/reset")
    proposal = post("/api/stalls", VENDOR)
    w = post(f"/api/proposals/{proposal['id']}/words", {"option": proposal["options"][0]["key"]})
    text = w["messages"][0]["text"]
    assert w["messages"][0]["written_by"] == "model: stand-in"
    assert "—" not in text and "sorry, your 2020" in text
