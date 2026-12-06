"""Checks that a job is started and finished by a person (spec 139). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402
from backend import repo  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}


def tech(name):
    return {"X-Role": "technician", "X-Person": name}


def get(path, who=MANAGER, status=200):
    r = client.get(path, headers=who)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, who=MANAGER, body=None, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def fresh():
    post("/api/reset")
    return get("/api/day")


def order(ro_id, who=MANAGER):
    return next(o for o in get("/api/day", who)["orders"] if o["id"] == ro_id)


def clear(o):
    """Every part the job needs is here."""
    return not o["short_of_parts"] and not o["parts_blocked"]


def running(day):
    """A job the plan has under way at 10:30, with its parts here."""
    return next(o for o in day["orders"] if o["status"] == "in_progress" and clear(o))


def with_a_next_job(day):
    """A job under way whose technician has another job after it, and a time when the first is 20 minutes or more past
    its planned end and the second would be under way by the clock."""
    for first in day["orders"]:
        if first["status"] != "in_progress" or not clear(first):
            continue
        for then in day["orders"]:
            if then["technician"] == first["technician"] and then["status"] == "scheduled" and clear(then) and then["start_min"] >= first["end_min"]:
                at = max(first["end_min"] + 20, then["start_min"] + 5)
                if at < then["end_min"]:
                    return first, then, at
    raise AssertionError("the demo day has no technician with a job under way and another after it")


def test_a_job_is_started_and_finished_by_its_technician():
    day = fresh()
    job = running(day)
    me = tech(job["technician"])
    started = next(o for o in post(f"/api/jobs/{job['id']}/start", me)["day"]["orders"] if o["id"] == job["id"])
    assert (started["status"], started["started_min"], started["done_min"], started["over_min"]) == ("in_progress", 150, None, 0)
    post(f"/api/jobs/{job['id']}/start", me)  # twice changes nothing
    done = next(o for o in post(f"/api/jobs/{job['id']}/done", me)["day"]["orders"] if o["id"] == job["id"])
    assert job["end_min"] > 150 and (done["status"], done["done_min"], done["late"]) == ("done", 150, False), "done from that minute, before its planned end"
    post(f"/api/jobs/{job['id']}/done", me)
    log = [e for e in get("/api/log") if e["kind"] in ("job_started", "job_done")]
    name = next(t["name"] for t in day["technicians"] if t["id"] == job["technician"])
    assert [(e["kind"], e["detail"]["ro_id"], e["detail"]["by"]) for e in log] == [("job_done", job["id"], name), ("job_started", job["id"], name)]
    assert log[0]["detail"]["planned_end_min"] == job["end_min"]


def test_start_waits_for_its_time_and_its_parts():
    day = fresh()
    later = next(o for o in day["orders"] if o["status"] == "scheduled" and o["start_min"] > 150 and clear(o))
    assert "starts" in post(f"/api/jobs/{later['id']}/start", tech(later["technician"]), status=409)["detail"]
    assert "part" in post("/api/jobs/RO-1013/start", tech("Pooja"), status=409)["detail"], "RO-1013 has no gasket kit"
    job = running(day)
    assert "started" in post(f"/api/jobs/{job['id']}/done", tech(job["technician"]), status=409)["detail"]
    post("/api/jobs/RO-9999/start", MANAGER, status=404)
    assert get("/api/day") == day, "a refused mark keeps nothing"


def test_only_the_jobs_technician_or_the_manager_marks_it():
    day = fresh()
    job = running(day)
    other = next(t["id"] for t in day["technicians"] if t["id"] != job["technician"])
    post(f"/api/jobs/{job['id']}/start", tech(other), status=403)
    post(f"/api/jobs/{job['id']}/start", PARTS, status=403)
    assert order(job["id"])["started_min"] is None
    post(f"/api/jobs/{job['id']}/start", MANAGER)
    post(f"/api/jobs/{job['id']}/done", tech(other), status=403)
    post(f"/api/jobs/{job['id']}/done", MANAGER)
    assert [e["detail"]["by"] for e in get("/api/log")[:2]] == ["Leela Nair", "Leela Nair"]
    assert order(job["id"])["status"] == "done"


def test_a_started_job_runs_over_until_it_is_done():
    day = fresh()
    first, then, at = with_a_next_job(day)
    me = tech(first["technician"])
    post(f"/api/jobs/{first['id']}/start", me)
    post("/api/clock", MANAGER, {"now_min": at})
    over = at - first["end_min"]
    late = at > first["promise_min"]
    now = order(first["id"])
    assert (now["status"], now["over_min"], now["late"]) == ("in_progress", over, late), "still under way, and running over"
    assert order(then["id"])["status"] == "scheduled", "their next job has not started, whatever the clock says"
    watched = next(w for w in get("/api/today")["watch"] if w["ro_id"] == first["id"])
    assert watched["over_min"] == over and watched["state"] == ("late" if late else "at_risk") and str(over) in watched["why"]
    who = next(t for t in get("/api/technicians")["technicians"] if t["id"] == first["technician"])
    assert who["state"] == "working" and who["current"]["ro_id"] == first["id"] and who["current"]["over_min"] == over
    mine = get("/api/day", me)["orders"]
    assert next(o for o in mine if o["id"] == first["id"])["over_min"] == over, "the technician is sent the same"
    post(f"/api/jobs/{first['id']}/done", me)
    assert (order(first["id"])["status"], order(first["id"])["done_min"], order(first["id"])["over_min"]) == ("done", at, 0)
    assert order(then["id"])["status"] == "in_progress", "once it is done the next job follows the plan again"
    assert all(w["ro_id"] != first["id"] or w["state"] == "late" for w in get("/api/today")["watch"])


def test_unmarked_jobs_follow_the_plan():
    day = fresh()
    assert all((o["started_min"], o["done_min"], o["over_min"]) == (None, None, 0) for o in day["orders"])
    for o in day["orders"]:
        if clear(o):
            assert o["status"] == repo.status_of(o["start_min"], o["end_min"], day["now_min"]), o["id"]
    assert day["summary"]["done"] == sum(o["end_min"] <= 150 for o in day["orders"])


def test_a_started_job_is_not_moved_by_a_new_plan():
    day = fresh()
    job = next(o for o in sorted(day["orders"], key=lambda o: o["start_min"]) if o["status"] == "scheduled" and o["start_min"] > 150 and clear(o))
    post("/api/clock", MANAGER, {"now_min": job["start_min"]})
    assert order(job["id"])["status"] == "scheduled", "by the clock it has not been taken apart yet"
    assert job["id"] not in repo.load_engine(app_module.conn())[3]
    post(f"/api/jobs/{job['id']}/start", tech(job["technician"]))
    assert order(job["id"])["status"] == "in_progress"
    assert job["id"] in repo.load_engine(app_module.conn())[3], "the planner keeps a started job where it is"


def test_a_finished_job_makes_the_car_ready():
    day = fresh()
    job = running(day)
    row = lambda: next(c for c in get("/api/customers")["customers"] if c["ro_id"] == job["id"])
    assert row()["car"] == "in_bay" and row()["ready_min"] == job["end_min"]
    post(f"/api/jobs/{job['id']}/start", MANAGER)
    post(f"/api/jobs/{job['id']}/done", MANAGER)
    assert (row()["car"], row()["ready_min"]) == ("ready", 150)
