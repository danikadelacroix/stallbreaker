"""Checks that the people a plan changes are told (spec 125). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402
from supplier_events import supplier_event  # noqa: E402

from backend import app as app_module  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)

# On the fresh day the recommended plan for RO-1013 moves it from Bay 7 at 10:30 to Bay 4 at 11:30 (Pooja), moves
# RO-1024 from Bay 4 to Bay 7 at 11:20 (Diya), and makes RO-1013's customer late: ready 14:30, promised 14:00.


def post(path, body=None, status=200, who=None):
    """`who` is the technician asking; without one it is the service manager (spec 138)."""
    if path.startswith(("/api/late/", "/api/requests/")):  # a reply about an ordered part names which order (Anjali's request ids)
        r = supplier_event(client, path, body)
    else:
        r = client.post(path, json=body, headers={"X-Role": "technician", "X-Person": who} if who else None)
    assert r.status_code == status, r.text
    return r.json()


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    return chosen


def now():
    r = client.get("/api/roles")
    assert r.status_code == 200, r.text
    return r.json()


def told(r, who):
    """The notices waiting on one technician."""
    return [i for i in r["todo"]["technician"] if i["kind"] == "plan_changed" and i["technician"] == who]


def to_tell(r):
    return [i for i in r["todo"]["manager"] if i["kind"] == "tell_customer"]


def decisions():
    return [e for e in client.get("/api/log").json() if e["kind"] in ("stall_resolved", "part_late_replanned", "source_switched")]


def test_an_approved_plan_tells_the_technicians_it_moves():
    post("/api/reset")
    chosen = approve(post("/api/stalls", VENDOR))
    r = now()
    pooja, diya = told(r, "Pooja"), told(r, "Diya")
    assert [i["ro_id"] for i in pooja] == ["RO-1013"] and [i["ro_id"] for i in diya] == ["RO-1024"]
    for said in ("Bay 7", "10:30", "Bay 4", "11:30", "gasket kit", chosen["source_name"]):
        assert said in pooja[0]["text"], (said, pooja[0]["text"])
    assert "Bay 4" in diya[0]["text"] and "Bay 7" in diya[0]["text"] and "gasket" not in diya[0]["text"], "only the stalled job's notice is about the part"
    assert all(i["notice_id"] and i["title"] for i in pooja + diya)
    kinds = [i["kind"] for i in r["todo"]["technician"]]
    assert kinds == sorted(kinds, key=lambda k: k != "plan_changed"), "a changed plan comes before anything else on a technician's list"
    assert told(r, "Meera") == [], "nobody else is told"


def test_got_it_marks_a_notice_seen():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    post("/api/clock", {"now_min": 165})
    notice = told(now(), "Pooja")[0]
    post(f"/api/notices/{notice['notice_id']}/done", who="Pooja")
    r = now()
    assert told(r, "Pooja") == [] and len(told(r, "Diya")) == 1
    post(f"/api/notices/{notice['notice_id']}/done", who="Pooja")  # twice changes nothing
    seen = [n for n in decisions()[0]["notices"] if n["who"] == "Pooja"]
    assert len(seen) == 1 and seen[0]["done_min"] == 165, "seen at the time on the shop's clock"
    post("/api/notices/9999/done", status=404)


def test_the_customer_is_the_managers_to_tell():
    post("/api/reset")
    proposal = post("/api/stalls", VENDOR)
    card = post(f"/api/proposals/{proposal['id']}/words", {"option": proposal["options"][0]["key"]})
    approve(proposal)
    tell = to_tell(now())
    assert [(i["ro_id"], i["text"], i["written_by"]) for i in tell] == [("RO-1013", card["messages"][0]["text"], "fixed wording")]
    assert "2020 Ford Explorer" in tell[0]["title"]
    post(f"/api/notices/{tell[0]['notice_id']}/done")
    assert to_tell(now()) == []
    done = [n for n in decisions()[0]["notices"] if n["kind"] == "tell_customer"]
    assert len(done) == 1 and done[0]["ro_id"] == "RO-1013" and done[0]["done_min"] == 150


def test_the_manager_and_the_log_see_who_knows():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    r = now()
    assert {(i["technician"], i["ro_id"]) for i in r["unseen"]} == {("Pooja", "RO-1013"), ("Diya", "RO-1024")}
    assert all(i["kind"] != "plan_changed" for i in r["todo"]["manager"]), "a technician's notice is not the manager's work"
    known = sorted((n["kind"], n["who"] or "", n["done_min"]) for n in decisions()[0]["notices"])
    assert known == [("plan_changed", "Diya", None), ("plan_changed", "Pooja", None), ("tell_customer", "", None)]
    post(f"/api/notices/{told(r, 'Pooja')[0]['notice_id']}/done", who="Pooja")
    assert {i["technician"] for i in now()["unseen"]} == {"Diya"}


def test_a_newer_plan_replaces_what_was_not_seen():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    first = now()
    post(f"/api/notices/{told(first, 'Diya')[0]['notice_id']}/done", who="Diya")  # Diya saw hers; Pooja and the customer did not
    again = post("/api/late/replan", {**GASKET, "arrives_min": 300})   # the vendor now says 13:00
    chosen = approve(again)
    r = now()
    pooja, tell = told(r, "Pooja"), to_tell(r)
    assert len(pooja) == 1 and pooja[0]["notice_id"] != told(first, "Pooja")[0]["notice_id"], "only the newest notice is left"
    arrives = f"{8 + chosen['arrives_min'] // 60:02d}:{chosen['arrives_min'] % 60:02d}"
    assert arrives in pooja[0]["text"] and chosen["source_name"] in pooja[0]["text"], "the newest notice carries the newest plan"
    assert len(tell) == 1 and tell[0]["notice_id"] != to_tell(first)[0]["notice_id"]
    older = decisions()[1]["notices"]
    assert {n["kind"]: n["closed_because"] for n in older if n["who"] != "Diya"} == {"plan_changed": "replaced", "tell_customer": "replaced"}
    post(f"/api/notices/{tell[0]['notice_id']}/done")  # the customer is told the new time
    third = post("/api/late/replan", {**GASKET, "arrives_min": 360})
    approve(third)
    assert len(to_tell(now())) == 1, "a customer already told is told again when the time changes"


def test_a_job_that_changes_hands_tells_both():
    from backend import notices
    change = {"ro_id": "RO-2000", "description": "Oil service",
              "before": {"start_min": 200, "end_min": 230, "technician": "Riya", "bay": "Bay 2"},
              "after": {"start_min": 240, "end_min": 270, "technician": "Kavya", "bay": "Bay 3"}}
    made = {m["who"]: m for m in notices.for_changes([change], None)}
    assert set(made) == {"Riya", "Kavya"}
    assert "no longer yours" in made["Riya"]["text"] and "Kavya" in made["Riya"]["text"]
    assert "now yours" in made["Kavya"]["text"] and "Bay 3" in made["Kavya"]["text"] and "12:00" in made["Kavya"]["text"]
    same = {**change, "after": {**change["before"]}}
    assert notices.for_changes([same], None) == [], "a job that did not move tells nobody"


def test_notices_are_cleared_by_a_reset_and_reading_changes_nothing():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    before = (client.get("/api/day").json(), client.get("/api/log").json(), now())
    for _ in range(3):
        now()
        client.get("/api/log")
    assert (client.get("/api/day").json(), client.get("/api/log").json(), now()) == before
    post("/api/reset")
    r = now()
    assert told(r, "Pooja") == [] and to_tell(r) == [] and r["unseen"] == []
    post("/api/notices/1/done", status=404)
