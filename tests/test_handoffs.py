"""Checks on the fixes from the prototype audit (spec 118). Run:  .venv/bin/python -m pytest -q"""
import os
import shutil
import sys
import tempfile
from dataclasses import replace

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, claims, db, repo, seed  # noqa: E402
from shopcore import Assign, Plan, Seg, Source, Stall, validate  # noqa: E402

from supplier_events import supplier_event  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}


def post(path, body=None):
    if path.startswith(("/api/late/", "/api/requests/")):
        return supplier_event(client, path, body)
    return client.post(path, json=body)


def order(ro_id):
    return next(o for o in client.get("/api/day").json()["orders"] if o["id"] == ro_id)


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    r = post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    assert r.status_code == 200, r.text
    return chosen


def committed_day_passes_the_checker():
    """Rule 7: the day as stored, not a draft, keeps every rule."""
    conn = app_module.conn()
    shop, jobs, plan, pinned, blocks = repo.load_engine(conn)
    now = db.get_meta(conn, "now_min", 0)
    return validate(shop, jobs, plan, now, prev=plan, pinned=pinned, blocks=blocks)


def test_reports_survive_draft_recalculation_and_dismissal(monkeypatch):
    post("/api/reset")
    assert post("/api/shortages", GASKET).status_code == 200
    first = post("/api/stalls", GASKET)
    assert first.status_code == 200
    other = {"ro_id": "RO-1007", "part_id": "TMG-TNS"}
    with monkeypatch.context() as patch:
        def unexpected_solver(*args, **kwargs):
            pytest.fail("Recording an observation must not run the solver")

        patch.setattr(app_module.stalls, "_solve", unexpected_solver)
        assert post("/api/shortages", other).json() == other
    assert client.get(f"/api/proposals/{first.json()['id']}").json()["status"] == "open"
    again = post("/api/stalls", {**GASKET, "force_source": "east"})
    assert again.status_code == 200
    assert client.get(f"/api/proposals/{first.json()['id']}").json()["status"] == "replaced"
    assert post(f"/api/proposals/{again.json()['id']}/dismiss").status_code == 200
    day = client.get("/api/day").json()
    assert day["open_proposal_id"] is None
    assert {(o["id"], p["part_id"]) for o in day["orders"] for p in o["parts"] if p["reported_missing"]} == {
        tuple(GASKET.values()), tuple(other.values()),
    }
    rows = app_module.conn().execute("SELECT ro_id, part_id FROM reported_shortages")
    assert {tuple(row) for row in rows} == {tuple(GASKET.values()), tuple(other.values())}


def test_an_open_shortage_is_visible_alongside_an_unreceived_request():
    post("/api/reset")
    post("/api/precheck/order")
    tensioner = {"ro_id": "RO-1017", "part_id": "TMG-TNS"}
    assert post("/api/shortages", tensioner).status_code == 200

    def part():
        return next(p for p in order(tensioner["ro_id"])["parts"] if p["part_id"] == tensioner["part_id"])

    assert part()["reported_missing"] and part()["request"]["state"] == "requested"
    assert post("/api/requests/answer", {**tensioner, "answer": "confirmed"}).status_code == 200
    assert part()["reported_missing"] and part()["request"]["state"] == "confirmed"
    draft = post("/api/stalls", tensioner)
    assert draft.status_code == 200, draft.text
    assert post(f"/api/proposals/{draft.json()['id']}/dismiss").status_code == 200
    assert part()["reported_missing"]
    assert post("/api/requests/answer", {**tensioner, "answer": "received"}).status_code == 200
    assert not part()["reported_missing"] and part()["request"]["state"] == "received"


def test_an_unreceived_part_keeps_the_job_waiting():
    post("/api/reset")
    post("/api/precheck/order")  # RO-1017's tensioner is ordered from North
    post("/api/clock", {"now_min": 600})
    o = order("RO-1017")
    request = next(p["request"] for p in o["parts"] if p["request"])
    assert o["status"] == "waiting_for_part" and o["parts_blocked"] and request["state"] == "requested"
    assert request["chase"] in ("no_answer", "not_here"), "it stays on the chase list"
    post("/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "received"})
    resumed = order("RO-1017")
    assert resumed["status"] == "scheduled" and resumed["start_min"] >= 600
    assert resumed["end_min"] - resumed["start_min"] == o["end_min"] - o["start_min"]


def test_a_refusal_keeps_the_work_that_was_left():
    post("/api/reset")
    post("/api/clock", {"now_min": 165})  # RO-1013 started at 10:30: 15 of its 180 minutes are done
    stall = post("/api/stalls", {**GASKET, "force_source": "oem"}).json()
    approve(stall)
    post("/api/clock", {"now_min": 330})  # it has waited in its bay for nearly three hours
    refused = post("/api/late/replan", {**GASKET, "cannot_supply": True})
    assert refused.status_code == 200, refused.text
    for option in refused.json()["options"]:
        resume = option["stalled_job"]
        assert resume["end_min"] - resume["start_min"] == 165, option["key"]


def test_refusal_preserves_the_mechanics_other_work(monkeypatch):
    conn = db.connect(":memory:")
    monkeypatch.setitem(app_module._shared, "main", conn)
    try:
        conn.executescript("""
            INSERT INTO stores VALUES ('home', 'Home', 1, 0);
            INSERT INTO technicians VALUES ('A', 'A', '["repair"]');
            INSERT INTO bays VALUES ('B1', 'Bay 1', 'lift'), ('B2', 'Bay 2', 'lift');
            INSERT INTO suppliers VALUES ('old', 'Old', 'supplier', 85, 0), ('vendor', 'Vendor', 'supplier', 15, 0);
            INSERT INTO parts VALUES ('WTR-GSK', 'Gasket', 0, NULL);
            INSERT INTO repair_orders (id, vehicle, job_code, description, minutes, skill, bay_kinds, release_min, promise_min)
            VALUES ('RO-1013', 'Held car', 'repair', 'Held car', 50, 'repair', '["lift"]', 0, 200),
                   ('RO-1014', 'Other car', 'repair', 'Other car', 30, 'repair', '["lift"]', 0, 200);
            INSERT INTO ro_parts VALUES ('RO-1013', 'WTR-GSK', 1);
            INSERT INTO assignments VALUES ('RO-1013', 85, 115, 'A', 'B1'), ('RO-1014', 45, 75, 'A', 'B2');
            INSERT INTO segments (ro_id, kind, start_min, end_min, tech_id, bay_id)
            VALUES ('RO-1013', 'done', 0, 20, 'A', 'B1'), ('RO-1013', 'hold', 20, 85, NULL, 'B1');
        """)
        claims.place(conn, "RO-1013", "WTR-GSK", 1, "old", "Old", 85, 0, 20)
        db.set_meta(conn, "now_min", 60)
        response = post("/api/late/replan", {**GASKET, "cannot_supply": True})
        assert response.status_code == 200, response.text
        for option in response.json()["options"]:
            assert option["assignments"]["RO-1014"] == {"start_min": 45, "end_min": 75, "technician": "A", "bay": "B2"}
            assert option["stalled_job"] == {"start_min": 75, "end_min": 105, "technician": "A", "bay": "B1"}
    finally:
        conn.close()


def test_a_plan_past_closing_needs_the_manager():
    post("/api/reset")
    post("/api/clock", {"now_min": 300})
    p = post("/api/stalls", {"ro_id": "RO-1017", "part_id": "TMG-KIT", "force_source": "oem"}).json()
    late = [o for o in p["options"] if max(a["end_min"] for a in o["assignments"].values()) > 600]
    assert late, "this stall from the OEM pushes work past 18:00"
    for option in p["options"]:
        past = max(a["end_min"] for a in option["assignments"].values()) > 600
        assert any("closing" in reason for reason in option["needs_you"]) == past, option["key"]


def test_the_checker_refuses_an_incomplete_stalled_job():
    post("/api/reset")
    post("/api/clock", {"now_min": 165})
    conn = app_module.conn()
    shop, jobs, plan, pinned, blocks = repo.load_engine(conn)
    started = plan.assign["RO-1013"]
    source = Source("shelf", "Found on the shelf", 0, 0.0)  # the part turns up at once, so the car resumes now
    stall = Stall("RO-1013", "Water pump gasket kit", (source,))
    resume = Assign(165, started.end, started.tech, started.bay)
    done = Seg("RO-1013", started.start, 165, started.tech, started.bay, "done")
    whole = Plan(assign={**plan.assign, "RO-1013": resume}, source=source, extra=[done])
    assert validate(shop, jobs, whole, 165, prev=plan, stall=stall, pinned=pinned, blocks=blocks), "a complete plan passes"
    one_minute = Plan(assign={**plan.assign, "RO-1013": replace(resume, end=166)}, source=source, extra=[done])
    with pytest.raises(AssertionError, match="work left"):
        validate(shop, jobs, one_minute, 165, prev=plan, stall=stall, pinned=pinned, blocks=blocks)
    no_segments = Plan(assign=dict(whole.assign), source=source)
    with pytest.raises(AssertionError, match="work done"):
        validate(shop, jobs, no_segments, 165, prev=plan, stall=stall, pinned=pinned, blocks=blocks)


def test_the_three_role_handoff():
    post("/api/reset")
    note = post("/api/intake", {"text": "1013 no gasket kit"}).json()  # technician
    assert (note["kind"], note["ro_id"], note["part_id"]) == ("missing_part", "RO-1013", "WTR-GSK")
    chosen = approve(post("/api/stalls", GASKET).json())  # service manager
    assert committed_day_passes_the_checker()
    assert order("RO-1013")["start_min"] >= chosen["arrives_min"]
    assert post("/api/precheck/order").status_code == 200  # parts counter
    reply = post("/api/intake", {"text": "north confirmed the tensioner"}).json()
    assert (reply["kind"], reply["ro_id"]) == ("confirmed", "RO-1017")
    assert post("/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "confirmed"}).status_code == 200
    assert post("/api/requests/answer", {**GASKET, "answer": "received"}).status_code == 200  # technician: it is here
    assert committed_day_passes_the_checker()
    log = [e["kind"] for e in client.get("/api/log").json()]
    assert {"stall_resolved", "parts_ordered_ahead", "request_answered"} <= set(log)


def test_a_rehearsal_keeps_the_source_fixed_and_resets_cleanly():
    assert post("/api/reset").status_code == 200

    def gasket():
        return next(p for p in order("RO-1013")["parts"] if p["part_id"] == "WTR-GSK")

    assert gasket()["request"] is None
    assert not gasket()["reported_missing"]
    assert post("/api/shortages", GASKET).status_code == 200
    draft = post("/api/stalls", GASKET).json()
    first = approve(draft)
    revised = post("/api/late/replan", {**GASKET, "cannot_supply": True}).json()
    replacement = approve(revised)
    assert replacement["source_id"] != first["source_id"]
    assert post("/api/requests/answer", {**GASKET, "answer": "received"}).status_code == 200
    assert gasket()["request"]["state"] == "received"
    assert committed_day_passes_the_checker()
    assert post("/api/reset").status_code == 200
    assert gasket()["request"] is None
    assert not gasket()["reported_missing"]

    assert first["source_id"] != draft["no_replan"]["source_id"]
    for option in (first, replacement):
        assert option["same_source_wait"]["source_id"] == option["source_id"]
        assert option["same_source_wait"]["arrives_min"] == option["arrives_min"]


def test_the_shipped_day_matches_a_fresh_seed(tmp_path):
    shipped = os.path.join(ROOT, "backend", "demo_day.sqlite")
    assert os.path.exists(shipped), "a seeded day ships with the code"
    copy = tmp_path / "shipped.db"
    shutil.copyfile(shipped, copy)
    fresh = db.connect(str(tmp_path / "fresh.db"))
    seed.build(fresh)
    assert repo.day(db.connect(str(copy))) == repo.day(fresh), "regenerate it with: python -m backend.seed --ship"
