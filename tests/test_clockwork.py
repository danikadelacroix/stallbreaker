"""The day runs by itself (spec 154)."""
import pytest

from test_parts_day import MANAGER, PARTS, client, fresh, get, ordered_ahead, post, request, tech
from backend import agent, clockwork, days  # noqa: E402  after test_parts_day, which points the database at a scratch file


@pytest.fixture(autouse=True, scope="module")
def leave_a_fresh_day():
    """The test files share one day: leave it as a reset leaves it, for whichever file runs next."""
    yield
    post("/api/reset")

T0 = 1_000_000.0


@pytest.fixture(autouse=True)
def no_agent(monkeypatch):
    """These checks are about time and sources only: what StallBreaker does about them is spec 155."""
    monkeypatch.setattr(agent, "step", lambda conn: False)


@pytest.fixture
def real(monkeypatch):
    """Real time, moved by the test."""
    now = {"t": T0}
    monkeypatch.setattr(clockwork, "_now", lambda: now["t"])
    return now


@pytest.fixture
def on_time(monkeypatch):
    """Every outside supplier keeps its time, unless a test says otherwise."""
    fates = {}
    monkeypatch.setattr(clockwork, "_draw", lambda conn, row: fates.get(row["ro_id"], ("on_time", None)))
    return fates


def tick():
    return post("/api/clock/tick", MANAGER)


def test_a_new_day_runs_at_real_time_from_the_first_look(real):
    day = fresh()
    assert day["now_min"] == 150 and day["clock"] == {"running": True, "speed": 1}
    assert tick()["changed"], "the first look starts the clock"
    real["t"] += 600  # ten real minutes
    assert tick()["now_min"] == 160
    assert not tick()["changed"], "nothing due: nothing changes"


def test_the_manager_holds_and_speeds_the_clock(real):
    fresh()
    tick()
    post("/api/clock/run", MANAGER, {"running": False})
    real["t"] += 3600
    assert not tick()["changed"] and get("/api/day")["now_min"] == 150
    assert post("/api/clock/run", MANAGER, {"running": True, "speed": 30})["clock"] == {"running": True, "speed": 30}
    real["t"] += 60
    assert tick()["now_min"] == 180
    post("/api/clock/run", MANAGER, {"running": True, "speed": 5}, status=422)
    post("/api/clock/run", tech("Pooja"), {"running": False}, status=403)
    post("/api/clock/run", PARTS, {"running": False}, status=403)


def test_setting_the_clock_by_hand_carries_on_from_there(real):
    fresh()
    tick()
    post("/api/clock", MANAGER, {"now_min": 300})
    real["t"] += 600
    assert tick()["now_min"] == 310


def test_the_clock_stops_at_closing(real):
    fresh()
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 30})
    real["t"] += 3600
    assert tick()["now_min"] == 600
    assert get("/api/day")["clock"]["running"] is False


def test_sources_confirm_then_deliver_by_themselves(real, on_time):
    ordered_ahead()  # three parts ordered at 10:30
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 60  # 10 shop minutes: past the confirmations
    tick()
    day = get("/api/day")
    asked = [(o["id"], p["part_id"]) for o in day["orders"] for p in o["parts"] if p.get("request")]
    assert asked and all(request(day, *k)["state"] == "confirmed" for k in asked)
    latest = max(request(day, *k)["arrives_min"] for k in asked)
    post("/api/clock", MANAGER, {"now_min": latest - 1})
    real["t"] += 12  # two shop minutes more
    tick()
    day = get("/api/day")
    assert all(request(day, *k)["state"] == "received" for k in asked)
    said = [e for e in get("/api/log") if e["kind"] == "request_answered"]
    assert {e["detail"]["answer"] for e in said} == {"confirmed", "received"}
    assert all(e["detail"]["by"] == e["detail"]["source"] for e in said), "the source is who did it"


def vendor_order(ro="RO-1013", part="WTR-GSK"):
    """The service manager orders a missing part from the local vendor: a request the vendor has not confirmed yet."""
    fresh()
    p = post("/api/stalls", MANAGER, {"ro_id": ro, "part_id": part, "force_source": "vendor"})
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": p["options"][0]["key"], "plan_version": p["plan_version"], "ro_id": ro})
    assert request(get("/api/day"), ro, part)["state"] == "requested"


def test_a_late_supplier_that_the_plan_cannot_absorb_waits_for_the_manager(real, on_time):
    vendor_order()
    on_time["RO-1013"] = ("new_time", 240)
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 60
    tick()
    todo = get("/api/roles")["todo"]["manager"]
    assert any(i["kind"] == "late_part" and i["ro_id"] == "RO-1013" for i in todo)
    news = [e for e in get("/api/log") if e["kind"] == "source_news"]
    assert news and news[0]["detail"]["by"] == "Local vendor" and news[0]["at_min"] == 155


def test_a_late_supplier_the_plan_absorbs_is_simply_confirmed(real, on_time):
    vendor_order()
    on_time["RO-1013"] = ("new_time", 0)  # the same time: the plan holds
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 60
    tick()
    assert request(get("/api/day"), "RO-1013", "WTR-GSK")["state"] == "confirmed"
    assert not any(i["kind"] == "late_part" for i in get("/api/roles")["todo"]["manager"])


def test_a_source_that_cannot_supply_never_delivers(real, on_time):
    vendor_order()
    on_time["RO-1013"] = ("cannot_supply", None)
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 30})
    real["t"] += 3600
    tick()
    assert request(get("/api/day"), "RO-1013", "WTR-GSK")["state"] != "received"
    assert any(i["kind"] == "late_part" and i["ro_id"] == "RO-1013" for i in get("/api/roles")["todo"]["manager"])
    assert len([e for e in get("/api/log") if e["kind"] == "source_news"]) == 1, "news at most once"


def test_what_a_person_recorded_first_is_not_done_again(real, on_time):
    day = ordered_ahead()
    asked = [(o["id"], p["part_id"]) for o in day["orders"] for p in o["parts"] if p.get("request")]
    ro, part = asked[0]
    r = request(day, ro, part)
    post("/api/requests/answer", PARTS, {"ro_id": ro, "part_id": part, "answer": "confirmed",
                                         "request_id": r["request_id"], "request_revision": r["revision"]})
    tick()
    post("/api/clock/run", MANAGER, {"running": True, "speed": 10})
    real["t"] += 60
    tick()
    confirms = [e for e in get("/api/log") if e["kind"] == "request_answered" and e["detail"]["ro_id"] == ro and e["detail"]["answer"] == "confirmed"]
    assert len(confirms) == 1


def test_a_plan_can_still_be_approved_after_a_few_minutes(real):
    fresh()
    tick()
    p = post("/api/stalls", MANAGER, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    real["t"] += 180  # three shop minutes at real time
    tick()
    option = p["options"][0]
    assert all(c["before"]["start_min"] >= 153 for c in option["changes"] if c["ro_id"] != "RO-1013")
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": option["key"], "plan_version": p["plan_version"], "ro_id": "RO-1013"})
    approved = next(e for e in reversed(get("/api/log")) if e["kind"] == "stall_resolved")
    assert approved["at_min"] == 153, "logged when it was approved"


def test_a_plan_approved_later_is_worked_out_again_from_then(real):
    fresh()
    tick()
    p = post("/api/stalls", MANAGER, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    option = p["options"][0]
    real["t"] += 16 * 60
    tick()
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": option["key"], "plan_version": p["plan_version"], "ro_id": "RO-1013"})
    r = request(get("/api/day"), "RO-1013", "WTR-GSK")
    assert r["source_id"] == option["source_id"]
    assert r["arrives_min"] - 166 == option["arrives_min"] - p["now_min"], "ordered when it was approved, arriving as late as that makes it"
    approved = next(e for e in reversed(get("/api/log")) if e["kind"] == "stall_resolved")
    assert approved["at_min"] == 166


def test_a_source_confirming_does_not_void_a_plan_waiting_for_approval(real, on_time):
    ordered_ahead()
    tick()
    p = post("/api/stalls", MANAGER, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    post("/api/clock/run", MANAGER, {"running": True, "speed": 1})
    real["t"] += 6 * 60  # the three orders placed at 10:30 are confirmed at 10:35
    tick()
    assert all(e["detail"]["answer"] == "confirmed" for e in get("/api/log") if e["kind"] == "request_answered")
    assert get("/api/day")["open_proposal_id"] == p["id"], "still the plan to decide on"
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": p["options"][0]["key"], "plan_version": p["plan_version"], "ro_id": "RO-1013"})


def test_time_passing_does_not_make_a_screen_out_of_date(real):
    day_id = "d4" * 16
    h = {"X-Role": "manager", "X-Demo-Day": day_id}
    client.post("/api/reset", headers=h)
    seen = int(client.get("/api/day", headers=h).headers["X-Day-Version"])
    tick_r = client.post("/api/clock/tick", headers={**h, "X-Day-Version": str(seen)})
    assert tick_r.status_code == 200 and int(tick_r.headers["X-Day-Version"]) == seen + 1, "the clock's change is saved"
    real["t"] += 600
    client.post("/api/clock/tick", headers={**h, "X-Day-Version": str(seen)})
    first = client.post("/api/precheck/order", headers={**PARTS, "X-Demo-Day": day_id, "X-Day-Version": str(seen)})
    assert first.status_code == 200, "only the clock changed the day since this screen looked"
    again = client.post("/api/clock/run", headers={**h, "X-Day-Version": str(seen)}, json={"running": False})
    assert again.status_code == 409, "a person changed it since"
    days.forget_local()


class Kept:
    """Takes the place of the private storage: versions can be read back, never overwritten (as in tests/test_days.py)."""

    def __init__(self):
        self.blobs, self.puts = {}, 0

    def put(self, key, data):
        if key in self.blobs:
            raise days.StoreConflict(key)
        self.blobs[key] = bytes(data)
        self.puts += 1

    def get(self, key):
        return self.blobs.get(key)


@pytest.fixture
def store():
    """Storage is set up, and this process starts as a fresh server copy."""
    kept = Kept()
    days.forget_local()
    days.store = kept
    yield kept
    days.store = None
    days.forget_local()


def visit(day_id, path, seen, body=None, who=MANAGER):
    """One request from a browser on its own day. Returns (answer, the version it now knows)."""
    h = {**who, "X-Demo-Day": day_id, "X-Day-Version": str(seen)}
    r = client.get(path, headers=h) if body is None else client.post(path, headers=h, json=body)
    assert r.status_code == 200, f"{path}: {r.status_code} {r.text}"
    return r.json(), int(r.headers["X-Day-Version"])


def test_time_passing_alone_is_never_saved(real, store):
    day = "a6" * 16
    _, v = visit(day, "/api/reset", 0, {})
    _, v = visit(day, "/api/clock/tick", v, {})  # the first look starts the clock: that is saved
    saved = store.puts
    for _ in range(5):
        real["t"] += 120
        _, v2 = visit(day, "/api/clock/tick", v, {})
        assert v2 == v, "time alone makes no new version"
    assert store.puts == saved
    shown, _ = visit(day, "/api/day", v)
    assert shown["now_min"] == 160


def test_a_fresh_server_copy_shows_the_same_time(real, store):
    day = "b7" * 16
    _, v = visit(day, "/api/reset", 0, {})
    _, v = visit(day, "/api/clock/tick", v, {})
    real["t"] += 600
    here, _ = visit(day, "/api/day", v)
    days.forget_local()  # another server copy: it has only what was saved
    there, _ = visit(day, "/api/day", v)
    assert here["now_min"] == there["now_min"] == 160


def test_what_a_source_does_is_saved_at_its_own_minute(real, store, on_time):
    day = "c8" * 16
    _, v = visit(day, "/api/reset", 0, {})
    _, v = visit(day, "/api/clock/tick", v, {})
    _, v = visit(day, "/api/precheck/order", v, {}, PARTS)  # three parts ordered at 10:30
    saved = store.puts
    real["t"] += 240  # 10:34: nothing is due yet
    _, v = visit(day, "/api/clock/tick", v, {})
    assert store.puts == saved
    real["t"] += 480  # 10:42: the sources confirmed at 10:35
    shown, _ = visit(day, "/api/day", v)
    assert shown["now_min"] == 155, "time waits at what is due until a tick applies it"
    _, v = visit(day, "/api/clock/tick", v, {})
    assert store.puts == saved + 1, "one save for what happened"
    log, _ = visit(day, "/api/log", v)
    confirmed = [e for e in log if e["kind"] == "request_answered"]
    assert confirmed and all(e["at_min"] == 155 for e in confirmed)
    shown, _ = visit(day, "/api/day", v)
    assert shown["now_min"] == 162


def test_the_clock_stopping_at_closing_is_saved(real, store):
    day = "d9" * 16
    _, v = visit(day, "/api/reset", 0, {})
    _, v = visit(day, "/api/clock/tick", v, {})
    _, v = visit(day, "/api/clock/run", v, {"running": True, "speed": 30})
    saved = store.puts
    real["t"] += 3600
    shown, _ = visit(day, "/api/day", v)
    assert shown["now_min"] == 600 and shown["clock"]["running"]
    _, v = visit(day, "/api/clock/tick", v, {})
    assert store.puts == saved + 1
    shown, _ = visit(day, "/api/day", v)
    assert shown["clock"]["running"] is False
