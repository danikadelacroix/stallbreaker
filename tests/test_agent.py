"""StallBreaker acts within limits (spec 155)."""
import pytest

from test_parts_day import MANAGER, PARTS, client, fresh, get, post, tech
from backend import agent, clockwork  # noqa: E402  after test_parts_day, which points the database at a scratch file


@pytest.fixture(autouse=True, scope="module")
def leave_a_fresh_day():
    """The test files share one day: leave it as a reset leaves it, for whichever file runs next."""
    yield
    post("/api/reset")

T0 = 2_000_000.0


@pytest.fixture
def real(monkeypatch):
    now = {"t": T0}
    monkeypatch.setattr(clockwork, "_now", lambda: now["t"])
    monkeypatch.setattr(clockwork, "_draw", lambda conn, row: ("on_time", None))
    return now


def tick():
    return post("/api/clock/tick", MANAGER)


def log(kind):
    return [e for e in get("/api/log") if e["kind"] == kind]


def manager_todo():
    return get("/api/roles")["todo"]["manager"]


def test_only_the_manager_sets_how_much_it_does(real):
    day = fresh()
    assert day["autonomy"] == "act"
    assert post("/api/agent", MANAGER, {"level": "plan"})["autonomy"] == "plan"
    post("/api/agent", MANAGER, {"level": "everything"}, status=422)
    post("/api/agent", PARTS, {"level": "off"}, status=403)
    post("/api/agent", tech("Pooja"), {"level": "off"}, status=403)


def test_off_does_nothing(real):
    fresh()
    post("/api/agent", MANAGER, {"level": "off"})
    for _ in range(3):
        tick()
    assert not log("parts_ordered_ahead") and get("/api/day")["open_proposal_id"] is None


def test_it_orders_ahead_what_trades_nothing_off(real):
    before = fresh()
    tick()
    ordered = log("parts_ordered_ahead")
    assert ordered and ordered[0]["detail"]["by"] == "StallBreaker"
    assert all(a == b for a, b in zip([o["start_min"] for o in before["orders"]], [o["start_min"] for o in get("/api/day")["orders"]])), "the plan did not change"
    did = [i for i in manager_todo() if i["kind"] == "agent_did"]
    assert len(did) == 1 and did[0]["text"].startswith("Ordered")
    feed = get("/api/feed?role=manager")["items"]
    assert any(i["text"].startswith("StallBreaker ordered") for i in feed)


def test_undo_puts_it_back(real):
    fresh()
    stock_before = get("/api/stock")
    tick()
    action = next(i for i in manager_todo() if i["kind"] == "agent_did")
    post(f"/api/agent/actions/{action['action_id']}/undo", MANAGER)
    day = get("/api/day")
    assert not any(p.get("request") for o in day["orders"] for p in o["parts"]), "the orders are gone"
    assert get("/api/stock") == stock_before, "the shelf counts are back"
    assert not any(i["kind"] == "agent_did" for i in manager_todo())
    assert log("agent_undone")[0]["detail"]["by"] and not log("parts_ordered_ahead"), "its own log lines go with it"
    post(f"/api/agent/actions/{action['action_id']}/undo", MANAGER, status=409)
    tick()
    tick()
    assert not log("parts_ordered_ahead"), "what the manager took back is not done again"


def test_undo_takes_back_only_its_own_orders(real):
    fresh()
    tick()
    tick()  # StallBreaker goes on to draw up plans for RO-1013: that does not hide the undo
    action = next(i for i in manager_todo() if i["kind"] == "agent_did")
    job = next(o for o in get("/api/day")["orders"] if o["status"] == "in_progress" and not o["short_of_parts"])
    post("/api/notes/flag", tech(job["technician"]), {"ro_id": job["id"], "what": "help"})
    plans = get("/api/day")["open_proposal_id"]
    post(f"/api/agent/actions/{action['action_id']}/undo", MANAGER)
    assert any(i["kind"] == "flag" for i in manager_todo()), "the technician's update is still there"
    assert get("/api/proposals/" + plans)["ro_id"] == "RO-1013" if plans else True
    assert not any(p.get("request") for o in get("/api/day")["orders"] for p in o["parts"])


def test_undo_is_refused_once_its_order_has_moved_on(real):
    day = fresh()
    tick()
    action = next(i for i in manager_todo() if i["kind"] == "agent_did")
    asked = [(o["id"], p["part_id"], p["request"]) for o in get("/api/day")["orders"] for p in o["parts"] if p.get("request")]
    ro, part, r = asked[0]
    post("/api/requests/receive", PARTS, {"items": [{"ro_id": ro, "part_id": part, "request_id": r["request_id"], "request_revision": r["revision"]}]})
    assert not any(i["kind"] == "agent_did" for i in manager_todo())
    assert client.post(f"/api/agent/actions/{action['action_id']}/undo", headers=MANAGER).status_code == 409
    assert day


def test_undo_is_refused_once_the_moment_has_passed(real):
    fresh()
    tick()
    action = next(i for i in manager_todo() if i["kind"] == "agent_did")
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 60  # ten shop minutes
    tick()
    r = client.post(f"/api/agent/actions/{action['action_id']}/undo", headers=MANAGER)
    assert r.status_code == 409


def test_it_draws_up_plans_and_leaves_the_decision(real):
    fresh()
    post("/api/agent", MANAGER, {"level": "plan"})
    for _ in range(4):
        tick()
    day = get("/api/day")
    assert day["open_proposal_id"], "plans were drawn up without anyone asking"
    p = get(f"/api/proposals/{day['open_proposal_id']}")
    assert p["prepared_by"] == "StallBreaker"
    decide = next(i for i in manager_todo() if i["kind"] == "decide")
    assert "StallBreaker saw" in decide["text"]
    assert not log("parts_ordered_ahead") and not log("stall_resolved"), "at 'plan' it carries nothing out"
    first = day["open_proposal_id"]
    tick()
    assert get("/api/day")["open_proposal_id"] == first, "one decision at a time"


def test_plans_that_can_no_longer_be_approved_are_drawn_up_again(real):
    fresh()
    post("/api/agent", MANAGER, {"level": "plan"})
    tick()
    tick()
    first = get("/api/day")["open_proposal_id"]
    assert first
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 120  # twenty shop minutes
    tick()
    second = get("/api/day")["open_proposal_id"]
    assert second and second != first
    assert get(f"/api/proposals/{second}")["ro_id"] == get(f"/api/proposals/{first}")["ro_id"], "the same shortage, drawn up again"


def test_it_carries_out_a_plan_that_trades_nothing_off(real, monkeypatch):
    fresh()
    tick()  # orders ahead first
    monkeypatch.setattr(agent, "_decision_needed", lambda conn, p: False)
    tick()
    done = log("stall_resolved")
    assert done and done[-1]["detail"]["decided_by"] == "agent" and done[-1]["detail"]["by"] == "StallBreaker"
    assert any(i["kind"] == "agent_did" and "Nothing else changes" in i["text"] for i in manager_todo())


def test_a_job_that_runs_over_is_retimed(real):
    fresh()
    post("/api/agent", MANAGER, {"level": "plan"})
    day = get("/api/day")
    job = next(o for o in day["orders"] if o["status"] == "in_progress" and not o["short_of_parts"])
    who = tech(job["technician"])
    post(f"/api/jobs/{job['id']}/start", who)
    post("/api/notes/flag", who, {"ro_id": job["id"], "what": "over", "minutes": 60})
    tick()
    retimed = log("ran_over_retimed")
    assert retimed and retimed[0]["detail"]["ro_id"] == job["id"] and retimed[0]["detail"]["by"] == "StallBreaker"
    after = next(o for o in get("/api/day")["orders"] if o["id"] == job["id"])
    assert after["end_min"] == job["end_min"] + 60
    behind = [o for o in day["orders"] if o["technician"] == job["technician"] and o["start_min"] >= job["end_min"]]
    if behind:
        first = min(behind, key=lambda o: o["start_min"])
        moved = next(o for o in get("/api/day")["orders"] if o["id"] == first["id"])
        assert moved["start_min"] >= after["end_min"] or moved["technician"] != job["technician"], "the next job does not overlap"
    tick()
    assert len(log("ran_over_retimed")) == 1, "once for each time it is said"


def test_off_leaves_a_job_that_runs_over_alone(real):
    fresh()
    post("/api/agent", MANAGER, {"level": "off"})
    day = get("/api/day")
    job = next(o for o in day["orders"] if o["status"] == "in_progress" and not o["short_of_parts"])
    who = tech(job["technician"])
    post(f"/api/jobs/{job['id']}/start", who)
    post("/api/notes/flag", who, {"ro_id": job["id"], "what": "over", "minutes": 30})
    tick()
    assert not log("ran_over_retimed")
