"""A job without its part does not finish because the clock moved (spec 152)."""
from test_parts_day import MANAGER, fresh, get, post, tech

SHORT = {"RO-1007", "RO-1013", "RO-1017", "RO-1035", "RO-1040"}  # short of a part when the day opens, nothing ordered


def at(minute):
    post("/api/clock", MANAGER, {"now_min": minute})
    return get("/api/day", MANAGER), get("/api/today", MANAGER)


def test_the_day_opens_as_before():
    day = fresh()
    assert day["summary"]["waiting_for_part"] == 0 and {o["status"] for o in day["orders"]} == {"done", "in_progress", "scheduled"}


def test_a_job_with_no_part_waits_when_its_time_comes():
    fresh()
    day, today = at(200)  # 11:20: RO-1013 was due at 10:30 and RO-1007 at 10:45
    status = {o["id"]: o["status"] for o in day["orders"]}
    assert status["RO-1013"] == status["RO-1007"] == "waiting_for_part"
    assert status["RO-1017"] == "scheduled", "its time has not come"
    watched = {w["ro_id"]: w for w in today["watch"]}
    assert watched["RO-1013"]["state"] == "late" and "planned start at 10:30" in watched["RO-1013"]["why"] and "14:00" in watched["RO-1013"]["why"]


def test_at_the_end_of_the_day_nothing_without_a_part_is_done():
    fresh()
    day, today = at(495)  # 16:15
    waiting = {o["id"] for o in day["orders"] if o["status"] == "waiting_for_part"}
    assert waiting == SHORT
    assert all(o["short_of_parts"] for o in day["orders"] if o["id"] in SHORT), "still short after its planned time"
    assert today["promises"] == {"total": 40, "on_time": 35, "at_risk": 0, "late": 5}
    assert {w["ro_id"] for w in today["watch"]} == SHORT


def test_one_job_under_way_at_a_time():
    day = fresh()
    post("/api/clock", MANAGER, {"now_min": 400})
    mine = sorted((o for o in get("/api/day", MANAGER)["orders"] if o["technician"] == "Kavya" and o["status"] != "done" and not o["short_of_parts"]
                   and o["start_min"] <= 400), key=lambda o: o["start_min"])
    if len(mine) < 2:
        mine = None
        for name in {o["technician"] for o in day["orders"]}:
            jobs = sorted((o for o in get("/api/day", MANAGER)["orders"] if o["technician"] == name and not o["short_of_parts"] and o["start_min"] <= 400),
                          key=lambda o: o["start_min"])
            if len(jobs) >= 2:
                mine = jobs
                break
    assert mine, "the day has a technician with two jobs that could be started"
    first, second, who = mine[0], mine[1], tech(mine[0]["technician"])
    post(f"/api/jobs/{first['id']}/start", who)
    refused = post(f"/api/jobs/{second['id']}/start", who, status=409)
    assert first["id"] in refused["detail"] and "done" in refused["detail"]
    post(f"/api/jobs/{first['id']}/done", who)
    post(f"/api/jobs/{second['id']}/start", who)
