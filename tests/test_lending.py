"""Lending risk over the restock day, the lender's replacement, and "your part is here" (spec 151)."""
from test_parts_day import MANAGER, PARTS, fresh, get, post, tech

from backend import risk

GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}


def todo(who, role, kind):
    return [i for i in get("/api/roles", who)["todo"][role] if i["kind"] == kind]


def plan():
    """Pooja reports the gasket kit, the parts counter passes it on, the service manager opens the plans."""
    fresh()
    post("/api/shortages", tech("Pooja"), GASKET)
    post("/api/shortages/review", PARTS, {**GASKET, "answer": "different_quote"})
    return post("/api/stalls", MANAGER, GASKET)


def approve(p, key=None):
    option = next(o for o in p["options"] if key is None or o["key"] == key)
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": option["key"], "plan_version": p["plan_version"], "ro_id": p["ro_id"]})
    return option


def receive():
    part = next(x for o in get("/api/day", PARTS)["orders"] if o["id"] == "RO-1013" for x in o["parts"] if x["part_id"] == "WTR-GSK")
    r = part["request"]
    post("/api/requests/answer", PARTS, {**GASKET, "answer": "received", "request_id": r["request_id"], "request_revision": r["revision"]})


def test_the_risk_covers_one_working_day(monkeypatch):
    monkeypatch.setattr(risk, "history", lambda series: {"busy": (52.0,) * 4, "quiet": (0.0, 0.0, 1.0, 0.0)}.get(series, ()))
    busy, monthly, months = risk.shortage_risk("busy", 0)
    assert round(busy, 3) == round(1 - (25 / 26) ** 52, 3) and (monthly, months) == (52.0, 4), "52 a month is two a day: almost sure to be asked"
    assert busy > risk.RISK_LIMIT
    quiet, _, _ = risk.shortage_risk("quiet", 0)
    assert round(quiet, 4) == round((1 / 26) / 4, 4), "one sale in four months"
    assert risk.shortage_risk("quiet", 1)[0] == 0, "with one left, one sale is covered"
    assert risk.shortage_risk("busy", 1)[0] < busy, "more left is less risk"
    assert risk.shortage_risk("none", 0) == (None, 0, 0), "no history is unknown, not safe"


def test_the_store_that_lends_its_last_one_is_recommended_when_it_is_the_best_day():
    p = plan()
    by = {s["id"]: s for s in p["sources"]}
    north = by["north"]
    assert north["on_hand"] == 1 and north["safe"] and 0 < north["risk"] <= risk.RISK_LIMIT
    assert "would have 0 left" in north["risk_basis"] and "next working day" in north["risk_basis"]
    best = p["options"][0]
    assert best["source_id"] == "north" and p["engine_source_id"] == "north"
    assert (best["cost"], best["arrives_min"]) == (15, 190)
    assert best["late_minutes"] < by["vendor"]["outcome"]["late_minutes"], "quicker than the vendor, and cheaper"
    assert not any("risky" in reason for reason in best["needs_you"])


def test_the_lender_gets_its_replacement_ordered_by_the_parts_counter():
    p = plan()
    assert todo(PARTS, "parts", "restock") == []
    approve(p)
    (task,) = todo(PARTS, "parts", "restock")
    assert "Sister store North" in task["title"] and "replacement" in task["text"] and "RO-1013" in task["text"]
    assert todo(MANAGER, "manager", "restock") == [], "it waits on the parts counter"
    post(f"/api/notices/{task['notice_id']}/done", MANAGER, status=403)
    post(f"/api/notices/{task['notice_id']}/done", PARTS)
    assert todo(PARTS, "parts", "restock") == []
    decision = next(e for e in get("/api/log", MANAGER) if e["kind"] == "stall_resolved")
    assert [(n["kind"], n["done_min"] is not None) for n in decision["notices"] if n["kind"] == "restock"] == [("restock", True)]
    post(f"/api/notices/{task['notice_id']}/undo", PARTS)
    assert len(todo(PARTS, "parts", "restock")) == 1


def test_an_outside_supplier_needs_no_replacement():
    p = plan()
    forced = post("/api/stalls", MANAGER, {**GASKET, "force_source": "vendor"})
    approve(forced)
    assert todo(PARTS, "parts", "restock") == []


def test_the_technician_hears_the_part_is_here_and_when_the_job_starts():
    approve(plan())
    pooja = tech("Pooja")
    assert [i["kind"] for i in get("/api/roles", pooja)["todo"]["technician"]] == ["plan_changed"]
    post("/api/clock", MANAGER, {"now_min": 170})
    receive()
    now = get("/api/roles", pooja)
    (card,) = now["todo"]["technician"]
    assert card["kind"] == "part_here", "one card: it replaces the plan change she had not seen"
    assert "is here" in card["text"] and "11:10" in card["text"] and "Bay 7" in card["text"] and "moves it up" in card["text"]
    j = now["journey"]
    assert (j["step"], j["starts_min"]) == (4, 190), "the part is here, the job's start is still ahead"
    post(f"/api/notices/{card['notice_id']}/done", tech("Meera"), status=403)
    post(f"/api/notices/{card['notice_id']}/done", pooja)
    assert get("/api/roles", pooja)["todo"]["technician"] == []
    post("/api/clock", MANAGER, {"now_min": 190})
    assert get("/api/roles", pooja)["journey"]["starts_min"] is None, "at its start time the job is back on"


def test_moving_the_job_up_replaces_the_card_with_the_new_time():
    approve(plan())
    post("/api/clock", MANAGER, {"now_min": 170})
    receive()
    post("/api/jobs/RO-1013/move-up", MANAGER)
    (card,) = get("/api/roles", tech("Pooja"))["todo"]["technician"]
    assert card["kind"] == "plan_changed" and "10:50" in card["text"]
