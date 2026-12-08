"""API checks against a throwaway database. Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile
from uuid import UUID

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["STALLBREAKER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, repo  # noqa: E402
from shopcore import validate  # noqa: E402

from supplier_events import supplier_event  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)


def at_eleven():
    """Fresh day with the clock at 11:00, when RO-1013 has been on the lift for half an hour."""
    client.post("/api/reset")
    return client.post("/api/clock", json={"now_min": 180}).json()


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_day_has_a_full_valid_plan():
    day = client.get("/api/day").json()
    assert day["summary"]["orders"] == 40
    assert len(day["technicians"]) == 10 and len(day["bays"]) == 10
    assert all(o["bay"] and o["technician"] for o in day["orders"])
    assert day["summary"]["promises_at_risk"] == 0
    shop, jobs, plan, pinned, blocks = repo.load_engine(app_module.conn())
    assert validate(shop, jobs, plan) and not pinned and not blocks


def test_orders_list_their_parts_and_home_stock():
    day = client.get("/api/day").json()
    pump = [o for o in day["orders"] if o["description"] == "Water pump replacement"]
    assert pump, "the demo day should contain at least one water pump job"
    gasket = [p for p in pump[0]["parts"] if p["part_id"] == "WTR-GSK"][0]
    assert gasket["on_hand_home"] == 0 and pump[0]["short_of_parts"] is True


def test_clock_changes_statuses_but_not_the_plan():
    before = client.get("/api/day").json()
    after = client.post("/api/clock", json={"now_min": 300}).json()
    assert after["now_min"] == 300
    assert [(o["id"], o["start_min"], o["bay"]) for o in before["orders"]] == [(o["id"], o["start_min"], o["bay"]) for o in after["orders"]]
    assert after["summary"]["done"] > before["summary"]["done"]
    assert client.post("/api/clock", json={"now_min": 9999}).status_code == 422


def test_reset_is_repeatable():
    a = client.post("/api/reset").json()["day"]
    b = client.post("/api/reset").json()["day"]
    assert [(o["id"], o["vehicle"], o["promise_min"]) for o in a["orders"]] == [(o["id"], o["vehicle"], o["promise_min"]) for o in b["orders"]]
    assert a["now_min"] == 150


def test_stall_on_a_job_in_progress_offers_sources_and_a_checked_plan():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    assert p["status"] == "open" and p["in_progress"] is True
    by = {s["id"]: s for s in p["sources"]}
    assert by["north"]["safe"] and by["east"]["safe"], "North lends its last one for a day; East has plenty (spec 151)"
    assert 0.10 >= by["north"]["risk"] > by["east"]["risk"] == 0
    best = p["options"][0]
    assert best["proven_best"] and by[best["source_id"]]["safe"], "a risky store is never chosen unless forced"
    assert best["missed_promises"] <= p["no_replan"]["missed_promises"]
    assert best["late_minutes"] < p["no_replan"]["late_minutes"]
    assert best["stalled_job"]["start_min"] >= best["arrives_min"], "work resumes only after the part arrives"
    assert best["stalled_job"]["bay"] == p["current"]["bay"], "a dismantled car stays in its bay"


def test_forcing_a_source_is_honoured_and_rejected_when_impossible():
    client.post("/api/reset")
    forced = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_source": "north"}).json()
    assert all(o["source_id"] == "north" for o in forced["options"])
    assert client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_source": "nowhere"}).status_code == 422
    assert client.post("/api/stalls", json={"ro_id": "RO-9999", "part_id": "WTR-GSK"}).status_code == 404
    assert client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "OIL-FLT"}).status_code == 409


def test_approving_a_plan_changes_the_day_and_is_recorded():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    opt = p["options"][0]
    r = client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": opt["key"]})
    assert r.status_code == 200
    day = r.json()["day"]
    job = [o for o in day["orders"] if o["id"] == "RO-1013"][0]
    assert job["status"] == "waiting_for_part" and job["start_min"] == opt["stalled_job"]["start_min"]
    assert [p_ for p_ in job["parts"] if p_["part_id"] == "WTR-GSK"][0]["sourced_from"] == opt["source_name"]
    assert {s["kind"] for s in day["segments"] if s["ro_id"] == "RO-1013"} == {"done", "hold"}
    assert day["plan_version"] == p["plan_version"] + 1
    log = client.get("/api/log").json()
    assert log[0]["kind"] == "stall_resolved" and log[0]["detail"]["ro_id"] == "RO-1013"
    assert log[0]["detail"]["decided_by"] == "manager"
    # the live plan still obeys every rule, with the stalled job pinned and its bay blocked
    shop, jobs, plan, pinned, blocks = repo.load_engine(app_module.conn())
    assert "RO-1013" in pinned and blocks
    assert validate(shop, jobs, plan, day["now_min"], plan, pinned=pinned, blocks=blocks)
    # the same proposal cannot be approved twice, and the part cannot be reported again
    assert client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": opt["key"]}).status_code == 409
    assert client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).status_code == 409


def test_a_second_stall_plans_around_the_first():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": p["options"][0]["key"]})
    day = client.get("/api/day").json()
    later = [o for o in day["orders"] if o["status"] == "scheduled" and o["parts"]][0]
    q = client.post("/api/stalls", json={"ro_id": later["id"], "part_id": later["parts"][0]["part_id"]}).json()
    assert q["in_progress"] is False and q["options"]
    first = [o for o in day["orders"] if o["id"] == "RO-1013"][0]
    for opt in q["options"]:
        a = opt["assignments"]["RO-1013"]
        assert (a["start_min"], a["bay"]) == (first["start_min"], first["bay"]), "the first stalled job must not move"
        assert opt["stalled_job"]["start_min"] >= opt["arrives_min"]
    r = client.post(f"/api/proposals/{q['id']}/approve", json={"plan_version": q["plan_version"], "option": q["options"][-1]["key"]})
    assert r.status_code == 200
    shop, jobs, plan, pinned, blocks = repo.load_engine(app_module.conn())
    assert validate(shop, jobs, plan, day["now_min"], plan, pinned=pinned, blocks=blocks)


def test_a_stale_proposal_cannot_be_approved():
    client.post("/api/reset")
    a = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    b = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_source": "east"}).json()
    assert client.post(f"/api/proposals/{a['id']}/approve", json={"plan_version": a["plan_version"], "option": a["options"][0]["key"]}).status_code == 409
    assert client.get(f"/api/proposals/{b['id']}").json()["status"] == "open"
    assert client.post(f"/api/proposals/{b['id']}/dismiss").status_code == 200
    assert client.get(f"/api/proposals/{b['id']}").json()["status"] == "dismissed"


def test_parts_check_finds_shortfalls_and_says_which_can_be_fixed_quietly():
    client.post("/api/reset")
    chk = client.get("/api/precheck").json()
    flagged = {(f["ro_id"], f["part_id"]): f for f in chk["flagged"]}
    assert chk["fixable_without_replan"] + chk["need_a_decision"] == len(flagged) >= 3
    due_now = flagged[("RO-1013", "WTR-GSK")]
    assert due_now["start_min"] == chk["checked_at_min"] and not due_now["already_started"], "it starts this minute: not yet taken apart"
    assert due_now["fix"] is None and due_now["reason"] == "out_of_stock", "no source can arrive before it starts"
    for f in chk["flagged"]:
        if f["fix"]:
            assert f["fix"]["arrives_min"] <= f["start_min"], "a quiet fix must arrive before the job starts"
    # stock is handed out in start order: a part can be on the shelf and still not reach a later job
    assert any(f["reason"] == "claimed_by_earlier_jobs" for f in chk["flagged"])


def test_ordering_ahead_fixes_jobs_without_touching_the_schedule():
    client.post("/api/reset")
    before = client.get("/api/day").json()
    chk = client.get("/api/precheck").json()
    r = client.post("/api/precheck/order").json()
    assert len(r["placed"]) == chk["fixable_without_replan"] > 0
    after = r["day"]
    assert [(o["id"], o["start_min"], o["bay"], o["technician"]) for o in before["orders"]] == [(o["id"], o["start_min"], o["bay"], o["technician"]) for o in after["orders"]]
    assert r["precheck"]["fixable_without_replan"] == 0
    assert sum(o["short_of_parts"] for o in after["orders"]) == sum(o["short_of_parts"] for o in before["orders"]) - len({p["ro_id"] for p in r["placed"]})
    assert client.get("/api/log").json()[0]["kind"] == "parts_ordered_ahead"
    assert client.post("/api/precheck/order").json()["placed"] == [], "ordering twice must not order anything again"


def test_a_late_part_within_the_spare_time_changes_nothing():
    client.post("/api/reset")
    r = client.post("/api/precheck/order").json()
    job = r["placed"][0]
    spare = job["job_starts_min"] - job["arrives_min"]
    order = [o for o in r["day"]["orders"] if o["id"] == job["ro_id"]][0]
    part_id = [p["part_id"] for p in order["parts"] if p["sourced_from"]][0]
    ok = supplier_event(client, "/api/late/check", {"ro_id": job["ro_id"], "part_id": part_id, "arrives_min": job["job_starts_min"]}).json()
    assert ok["holds"] is True and ok["spare_min"] == 0 and spare >= 0
    done = supplier_event(client, "/api/late/confirm", {"ro_id": job["ro_id"], "part_id": part_id, "arrives_min": job["job_starts_min"]})
    assert done.status_code == 200
    again = [o for o in done.json()["day"]["orders"] if o["id"] == job["ro_id"]][0]
    assert again["start_min"] == order["start_min"]
    assert [p["arrives_min"] for p in again["parts"] if p["sourced_from"]] == [job["job_starts_min"]]
    # past the spare time it is no longer a simple confirmation
    assert supplier_event(client, "/api/late/confirm", {"ro_id": job["ro_id"], "part_id": part_id, "arrives_min": job["job_starts_min"] + 60}).status_code == 409


def test_a_late_part_for_a_dismantled_car_extends_the_blocked_bay():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    first = p["options"][0]
    client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": first["key"]})
    new_arrival = first["arrives_min"] + 60
    body = {"ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": new_arrival}
    assert supplier_event(client, "/api/late/check", body).json()["holds"] is False
    # other sources may now take over a late part (spec 113); this check is about staying with the same one
    proposal = supplier_event(client, "/api/late/replan", {**body, "force_source": first["source_id"]}).json()
    assert proposal["kind"] == "late_part"
    opt = proposal["options"][0]
    assert opt["stalled_job"]["start_min"] >= new_arrival and opt["stalled_job"]["bay"] == first["stalled_job"]["bay"]
    assert opt["stalled_job"]["end_min"] - opt["stalled_job"]["start_min"] == first["stalled_job"]["end_min"] - first["stalled_job"]["start_min"]
    day = client.post(f"/api/proposals/{proposal['id']}/approve", json={"plan_version": proposal["plan_version"], "option": opt["key"]}).json()["day"]
    hold = [s for s in day["segments"] if s["ro_id"] == "RO-1013" and s["kind"] == "hold"][0]
    assert hold["end_min"] == opt["stalled_job"]["start_min"]
    assert client.get("/api/log").json()[0]["kind"] == "part_late_replanned"
    shop, jobs, plan, pinned, blocks = repo.load_engine(app_module.conn())
    assert validate(shop, jobs, plan, day["now_min"], plan, pinned=pinned, blocks=blocks)
    assert supplier_event(client, "/api/late/check", {"ro_id": "RO-1001", "part_id": "OIL-FLT", "arrives_min": 300}).status_code == 409


# --- spec 107: why not this source? ---

def _rank(o):
    """The engine's own goal order for the recommended plan."""
    return (o["missed_promises"], o["late_minutes"], o["cost"], o["jobs_moved"])


def test_every_source_says_what_the_day_would_look_like():
    client.post("/api/reset")
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    best = p["options"][0]
    assert p["engine_source_id"] == best["source_id"]
    for s in p["sources"]:
        if not s["available"]:
            assert s["outcome"] is None and s["why_not"] is None
            continue
        o = s["outcome"]
        assert o["arrives_min"] == p["now_min"] + s["eta_min"] and o["cost"] == s["cost"]
        if s["id"] == best["source_id"]:
            assert s["why_not"] is None
            assert _rank(o) == _rank(best) and o["bay_blocked_min"] == best["bay_blocked_min"]
        else:
            assert s["why_not"], f"{s['name']} was not chosen and must say why"
            if s["safe"]:
                assert _rank(o) >= _rank(best), "no safe source may beat the one the engine chose"
    by = {s["id"]: s for s in p["sources"]}
    assert by["north"]["safe"] and "left until its replacement" in by["north"]["risk_basis"]  # spec 151
    # the reason names the first goal the source loses on
    depot = by["oem"]
    if depot["outcome"]["missed_promises"] > best["missed_promises"]:
        assert "promise" in depot["why_not"]


def test_forcing_a_source_still_names_the_engines_pick():
    client.post("/api/reset")
    free = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    forced = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_source": "east"}).json()
    assert forced["options"][0]["source_id"] == "east"
    assert forced["engine_source_id"] == free["engine_source_id"] != "east"


def test_a_proposal_comes_back_within_five_seconds():
    import time
    client.post("/api/reset")
    t0 = time.perf_counter()
    r = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    assert r.status_code == 200 and time.perf_counter() - t0 < 5.0


# --- spec 108: how late can the part be? ---

def test_a_plan_says_how_late_the_part_can_be():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    opt = p["options"][0]
    margin = opt["late_margin_min"]
    assert margin % 15 == 0 and 0 <= margin <= 240
    assert opt["late_margin_capped"] is (margin == 240)
    client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": opt["key"]})

    def missed_if_late_by(extra):
        r = supplier_event(client, "/api/late/check", {"ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": opt["arrives_min"] + extra}).json()
        return opt["missed_promises"] if r["holds"] else r["missed_promises"]

    assert missed_if_late_by(margin) <= opt["missed_promises"], "inside the margin no extra promise is lost"
    if not opt["late_margin_capped"]:
        assert missed_if_late_by(margin + 15) > opt["missed_promises"], "one step past the margin costs a promise"


# --- milestone 1: fixes found by the audit ---

def _order(day, ro_id):
    return [o for o in day["orders"] if o["id"] == ro_id][0]


def test_a_job_starting_this_minute_has_not_started():
    day = client.post("/api/reset").json()["day"]
    job = _order(day, "RO-1013")
    assert job["start_min"] == day["now_min"] and job["status"] == "scheduled"
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    assert p["in_progress"] is False and all(o["bay_blocked_min"] == 0 for o in p["options"]), "caught before the car is taken apart: no bay is blocked"
    day = at_eleven()
    assert _order(day, "RO-1013")["status"] == "waiting_for_part", "past its start with no kit on any shelf: it waits (spec 152)"
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    assert p["in_progress"] is True and p["options"][0]["bay_blocked_min"] > 0


def test_confirming_a_late_part_keeps_the_job_from_starting_without_it():
    client.post("/api/reset")
    r = client.post("/api/precheck/order").json()
    job = next(p for p in r["placed"] if p["arrives_min"] < p["job_starts_min"])  # needs some spare time
    order = _order(r["day"], job["ro_id"])
    part_id = [p["part_id"] for p in order["parts"] if p["sourced_from"]][0]
    day = supplier_event(client, "/api/late/confirm", {"ro_id": job["ro_id"], "part_id": part_id, "arrives_min": job["job_starts_min"]}).json()["day"]
    assert _order(day, job["ro_id"])["release_min"] == job["job_starts_min"]


def test_a_proposal_goes_stale_when_the_day_changes():
    client.post("/api/reset")
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    client.post("/api/clock", json={"now_min": 300})
    assert client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": p["options"][0]["key"]}).status_code == 409
    client.post("/api/reset")
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    assert client.post("/api/precheck/order").json()["placed"]
    assert client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": p["options"][0]["key"]}).status_code == 409


def test_checking_a_late_part_saves_nothing_until_asked():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    opt = p["options"][0]
    client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": opt["key"]})
    body = {"ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": opt["arrives_min"] + 60}
    before = client.get("/api/day").json()
    check = supplier_event(client, "/api/late/check", body).json()
    assert check["holds"] is False and "proposal" not in check and check["missed_promises"] >= opt["missed_promises"]
    assert client.get("/api/day").json() == before, "the preview must leave assignments, supplier ETA, and revision untouched"
    assert supplier_event(client, "/api/late/replan", body).json()["status"] == "open"
    assert client.get("/api/day").json()["open_proposal_id"] is not None


def test_the_same_stall_gives_the_same_plan_every_time():
    plans = []
    for _ in range(2):
        at_eleven()
        p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
        plans.append([(o["key"], o["source_id"], o["assignments"]) for o in p["options"]])
    assert plans[0] == plans[1]


def test_a_customer_whose_car_was_only_moved_is_not_told_about_a_part():
    from backend import stalls
    own = stalls._customer_message("Toyota Camry", "RO-1", 300, 330, waiting_for_part=True)
    other = stalls._customer_message("Honda Civic", "RO-2", 300, 330, waiting_for_part=False)
    assert "part" in own and "part" not in other
    assert "13:30" in own and "13:30" in other and "13:00" in other


def test_a_part_with_no_demand_history_is_not_called_safe():
    from backend import sourcing
    client.post("/api/reset")
    conn = app_module.conn()
    conn.execute("UPDATE parts SET series_id = 'no-such-series' WHERE id = 'WTR-GSK'")
    conn.commit()
    try:
        stores = [c for c in sourcing.candidates(conn, "WTR-GSK", 1) if c["kind"] == "sister_store" and c["available"]]
        assert stores and all(c["safe"] is False and c["risk"] is None for c in stores)
        assert all("no demand history" in c["risk_basis"] for c in stores)
    finally:
        client.post("/api/reset")


def test_a_stalled_job_that_has_to_move_is_counted_as_moved():
    client.post("/api/reset")
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    for o in p["options"]:
        moved = {c["ro_id"] for c in o["changes"]}
        assert ("RO-1013" in moved) == (o["stalled_job"] != p["current"])
        assert o["jobs_moved"] == len(o["changes"])


# --- spec 111, first step: say why a plan needs a person ---

def test_every_plan_says_why_it_needs_a_person():
    from backend import policy
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    opt = p["options"][0]
    assert opt["missed_promises"] > 0 and any("promise" in r for r in opt["needs_you"])
    quiet = dict(missed_promises=0, jobs_moved=0, cost=15, proven_best=True)
    assert policy.needs_a_person(quiet, source_safe=True, spend_limit=50) == []
    assert any("$85" in r for r in policy.needs_a_person(dict(quiet, cost=85), source_safe=True, spend_limit=50))
    assert any("lend" in r for r in policy.needs_a_person(quiet, source_safe=False, spend_limit=50))
    assert any("job" in r for r in policy.needs_a_person(dict(quiet, jobs_moved=2), source_safe=True, spend_limit=50))
    assert any("best" in r for r in policy.needs_a_person(dict(quiet, proven_best=False), source_safe=True, spend_limit=50))


# --- spec 104, fast version ---

def test_sample_of_demo_stalls_all_solve():
    import time
    day = client.post("/api/reset").json()["day"]
    pairs = [(o["id"], part["part_id"]) for o in day["orders"] if o["status"] != "done" for part in o["parts"]][::4][:10]
    assert len(pairs) == 10
    for ro_id, part_id in pairs:
        client.post("/api/reset")
        t0 = time.perf_counter()
        r = client.post("/api/stalls", json={"ro_id": ro_id, "part_id": part_id})
        assert r.status_code in (200, 409), f"{ro_id} {part_id}: {r.status_code} {r.text[:120]}"
        assert time.perf_counter() - t0 < 5.0
        if r.status_code == 200:
            assert r.json()["options"] and all(o["proven_best"] for o in r.json()["options"])


def test_a_shortfall_does_not_vanish_when_the_clock_moves():
    client.post("/api/reset")
    before = {(f["ro_id"], f["part_id"]) for f in client.get("/api/precheck").json()["flagged"]}
    day = client.post("/api/clock", json={"now_min": 180}).json()
    still_open = {o["id"] for o in day["orders"] if o["status"] != "done"}
    after = {(f["ro_id"], f["part_id"]) for f in client.get("/api/precheck").json()["flagged"]}
    assert after == {pair for pair in before if pair[0] in still_open}, "parts used by finished jobs are gone from the shelf"


def test_the_demo_day_has_exactly_its_five_designed_shortfalls():
    for now in (150, 180, 300):
        client.post("/api/reset")
        client.post("/api/clock", json={"now_min": now})
        flagged = {(f["ro_id"], f["part_id"]) for f in client.get("/api/precheck").json()["flagged"]}
        assert flagged == {("RO-1013", "WTR-GSK"), ("RO-1007", "TMG-TNS"), ("RO-1017", "TMG-TNS"), ("RO-1035", "BRK-PAD-F"), ("RO-1040", "BRK-PAD-F")}, now


# --- spec 109: hold the bay, or roll the car out? ---

def test_a_car_that_cannot_be_moved_keeps_its_bay_and_says_so():
    at_eleven()
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    for o in p["options"]:
        assert o["bay_decision"] == "hold" and o["rolled_out_until"] is None
        assert "cannot be moved" in o["bay_note"] and o["bay_blocked_min"] > 0


def test_a_job_that_has_not_started_has_no_bay_decision():
    client.post("/api/reset")
    p = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    assert all(o["bay_decision"] is None and o["bay_note"] is None for o in p["options"])


def test_every_job_says_whether_its_car_can_be_rolled_out():
    day = client.post("/api/reset").json()["day"]
    by_kind = {o["description"]: o["roll_out_min"] for o in day["orders"]}
    assert by_kind["Water pump replacement"] is None and by_kind["Timing belt"] is None, "engine apart: cannot move"
    assert by_kind["Front brake pads"] == 20, "wheels off: 20 minutes to make it movable"


def _stalls_in_progress(times=(180, 210, 240, 270, 300)):
    """Every (time, job, part) on the demo day where a movable car is on the lift."""
    for now in times:
        client.post("/api/reset")
        day = client.post("/api/clock", json={"now_min": now}).json()
        for o in day["orders"]:
            if o["status"] == "in_progress" and o["roll_out_min"] is not None:
                for part in o["parts"]:
                    yield now, o, part["part_id"]


def test_a_movable_car_gets_a_decision_with_a_reason_either_way():
    seen = set()
    for now, o, part_id in _stalls_in_progress(times=(180, 240)):
        client.post("/api/reset")
        client.post("/api/clock", json={"now_min": now})
        r = client.post("/api/stalls", json={"ro_id": o["id"], "part_id": part_id})
        if r.status_code != 200:
            continue
        for opt in r.json()["options"]:
            assert opt["bay_decision"] in ("hold", "roll_out") and opt["bay_note"]
            if opt["bay_decision"] == "roll_out":
                assert opt["bay_blocked_min"] == 0 and opt["rolled_out_until"] == now + o["roll_out_min"]
                assert any("rolled out" in reason for reason in opt["needs_you"])
            else:
                assert "cannot be moved" not in opt["bay_note"]
            seen.add(opt["bay_decision"])
    assert "hold" in seen


def _movable_stall_at_eleven():
    """A battery job that is on the lift at 11:00 and can be rolled out."""
    day = at_eleven()
    job = next(o for o in day["orders"] if o["status"] == "in_progress" and o["description"] == "Battery replacement")
    return day, job, job["parts"][0]["part_id"]


def test_on_a_day_with_free_bays_the_car_stays_put_and_the_card_says_why():
    _day, job, part_id = _movable_stall_at_eleven()
    p = client.post("/api/stalls", json={"ro_id": job["id"], "part_id": part_id}).json()
    assert p["forced_bay"] is None
    for o in p["options"]:
        assert o["bay_decision"] == "hold" and "could be rolled out" in o["bay_note"]


def test_a_manager_can_roll_the_car_out_anyway_and_approve_it():
    day, job, part_id = _movable_stall_at_eleven()
    now = day["now_min"]
    p = client.post("/api/stalls", json={"ro_id": job["id"], "part_id": part_id, "force_bay": "roll_out"}).json()
    assert p["forced_bay"] == "roll_out"
    opt = p["options"][0]
    assert opt["bay_decision"] == "roll_out" and opt["bay_blocked_min"] == 0
    assert opt["rolled_out_until"] == now + job["roll_out_min"]
    assert "You chose" in opt["bay_note"] and any("rolled out" in r for r in opt["needs_you"])
    rest = opt["stalled_job"]
    left = job["end_min"] - now
    assert rest["end_min"] - rest["start_min"] == left + job["set_up_min"], "what is left of the job, plus setting the car up again"
    assert rest["start_min"] >= opt["arrives_min"]

    after = client.post(f"/api/proposals/{p['id']}/approve", json={"plan_version": p["plan_version"], "option": opt["key"]}).json()["day"]
    mine = [s for s in after["segments"] if s["ro_id"] == job["id"]]
    assert [s["kind"] for s in mine] == ["done"], "no bay is held for a car that was rolled out"
    assert mine[0]["end_min"] == opt["rolled_out_until"] and mine[0]["bay"] == job["bay"]
    moved = _order(after, job["id"])
    assert moved["status"] == "waiting_for_part" and moved["minutes"] == left + job["set_up_min"]
    shop, jobs, plan, pinned, blocks = repo.load_engine(app_module.conn())
    assert job["id"] not in pinned, "a rolled-out car is an ordinary job again"
    assert (job["bay"], mine[0]["start_min"], mine[0]["end_min"]) in blocks, "its bay is busy until the car is out"
    assert validate(shop, jobs, plan, now, plan, pinned=pinned, blocks=blocks)
    log = client.get("/api/log").json()[0]["detail"]
    assert log["bay_decision"] == "roll_out"
    # its part can still run late like any other
    late = supplier_event(client, "/api/late/check", {"ro_id": job["id"], "part_id": part_id, "arrives_min": opt["arrives_min"] + 15})
    assert late.status_code == 200


def test_a_car_that_cannot_move_cannot_be_forced_out():
    at_eleven()
    r = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_bay": "roll_out"})
    assert r.status_code == 422 and "cannot be rolled out" in r.json()["detail"]
    client.post("/api/reset")
    r = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK", "force_bay": "roll_out"})
    assert r.status_code == 422, "a car that has not been taken apart has nothing to roll out"


def test_two_plans_that_look_the_same_are_shown_once():
    shown = lambda o: (o["source_id"], o["missed_promises"], o["late_minutes"], o["jobs_moved"], o["bay_blocked_min"], o["bay_decision"])
    _day, job, part_id = _movable_stall_at_eleven()
    for body in ({}, {"force_bay": "roll_out"}):
        _movable_stall_at_eleven()
        p = client.post("/api/stalls", json={"ro_id": job["id"], "part_id": part_id, **body}).json()
        assert len({shown(o) for o in p["options"]}) == len(p["options"]), "a second card must differ in something the manager can see"
        if len(p["options"]) == 1:
            assert p["options"][0]["title"] == "Recommended plan"


def test_proposal_cannot_be_approved_after_reset():
    client.post("/api/reset")
    original = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    client.post("/api/reset")
    current = client.post("/api/stalls", json={"ro_id": "RO-1017", "part_id": "TMG-TNS"}).json()
    assert current["id"] != original["id"]
    assert UUID(current["id"]).version == UUID(original["id"]).version == 4
    assert current["plan_version"] > original["plan_version"]
    old = client.post(f"/api/proposals/{original['id']}/approve", json={"plan_version": original["plan_version"], "option": original["options"][0]["key"]})
    assert old.status_code == 409
    current_url = f"/api/proposals/{current['id']}/approve"
    assert client.post(current_url, json={"plan_version": original["plan_version"], "option": current["options"][0]["key"]}).status_code == 409
    assert client.post(current_url, json={"option": current["options"][0]["key"]}).status_code == 422
    assert client.get("/api/day").json()["open_proposal_id"] == current["id"]
