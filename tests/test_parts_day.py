"""Checks for the parts counter's day (spec 141). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402
from backend import policy  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}
TENSIONER, PADS_A, PADS_B = ("RO-1017", "TMG-TNS"), ("RO-1035", "BRK-PAD-F"), ("RO-1040", "BRK-PAD-F")  # the three parts ordered ahead at 10:30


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


def ordered_ahead():
    """The demo day with its three quiet fixes ordered by the parts counter."""
    fresh()
    return post("/api/precheck/order", PARTS)["day"]


def order(day, ro_id):
    return next(o for o in day["orders"] if o["id"] == ro_id)


def request(day, ro_id, part_id):
    return next(p for p in order(day, ro_id)["parts"] if p["part_id"] == part_id)["request"]


def item(day, ro_id, part_id):
    r = request(day, ro_id, part_id)
    return {"ro_id": ro_id, "part_id": part_id, "request_id": r["request_id"], "request_revision": r["revision"]}


def part(stock, part_id):
    return next(p for p in stock["parts"] if p["part_id"] == part_id)


def todo(who, role, kind):
    return [i for i in get("/api/roles", who)["todo"][role] if i["kind"] == kind]


def test_a_delivery_is_marked_in_one_step():
    day = ordered_ahead()
    two = [item(day, *TENSIONER), item(day, *PADS_A)]
    post("/api/requests/receive", tech("Pooja"), {"items": two}, status=403)
    post("/api/requests/receive", PARTS, {"items": []}, status=422)
    not_current = {**item(day, *PADS_B), "request_id": "0" * 32}
    refused = client.post("/api/requests/receive", headers=PARTS, json={"items": [two[0], not_current]})
    assert refused.status_code in (404, 409), refused.text
    assert request(get("/api/day"), *TENSIONER)["state"] == "requested", "if one cannot be recorded, none is"
    before = len(get("/api/log"))
    day = post("/api/requests/receive", PARTS, {"items": two})["day"]
    assert [request(day, *which)["state"] for which in (TENSIONER, PADS_A, PADS_B)] == ["received", "received", "requested"]
    log = get("/api/log")
    assert len(log) == before + 2
    assert {(e["kind"], e["detail"]["ro_id"], e["detail"]["answer"], e["detail"]["by"]) for e in log[:2]} == {
        ("request_answered", "RO-1017", "received", "Jaya Bose"), ("request_answered", "RO-1035", "received", "Jaya Bose")}
    post("/api/requests/receive", PARTS, {"items": two})
    assert len(get("/api/log")) == before + 2, "marking them again changes nothing"


def test_a_count_is_corrected_and_shortages_follow():
    fresh()
    stock = get("/api/stock", PARTS)
    was = part(stock, "TMG-TNS")
    assert was["short"] > 0 and was["counted_min"] == stock["counted_min"], "nobody has corrected it yet"
    found = was["on_hand"] + was["short"]
    post("/api/clock", MANAGER, {"now_min": 160})  # ten minutes after the shelf was last counted
    after = post("/api/stock/count", PARTS, {"part_id": "TMG-TNS", "on_hand": found})["stock"]
    now = part(after, "TMG-TNS")
    assert (now["on_hand"], now["short"], now["counted_min"]) == (found, 0, 160) and stock["counted_min"] != 160
    assert all(p["counted_min"] == stock["counted_min"] for p in after["parts"] if p["part_id"] != "TMG-TNS")
    assert all(f["part_id"] != "TMG-TNS" for f in get("/api/precheck", PARTS)["flagged"]), "the shortage is gone at once"
    top = get("/api/log")[0]
    assert top["kind"] == "stock_counted" and top["detail"] == {"part_id": "TMG-TNS", "part": was["name"], "was": was["on_hand"], "now": found, "by": "Jaya Bose"}
    entries = len(get("/api/log"))
    post("/api/stock/count", PARTS, {"part_id": "TMG-TNS", "on_hand": found})
    assert len(get("/api/log")) == entries, "the same count again changes nothing"


def test_a_lower_count_leaves_a_job_short():
    fresh()
    stock = get("/api/stock")
    enough = next(p for p in stock["parts"] if p["status"] == "enough" and any(j["state"] == "on_shelf" and (j["start_min"] or 0) > 150 for j in p["jobs"]))
    post("/api/stock/count", tech("Pooja"), {"part_id": enough["part_id"], "on_hand": 0}, status=403)
    post("/api/stock/count", MANAGER, {"part_id": "NOPE-1", "on_hand": 3}, status=404)
    for count in (-1, 1000):
        post("/api/stock/count", MANAGER, {"part_id": enough["part_id"], "on_hand": count}, status=422)
    assert get("/api/stock") == stock, "a refused count keeps nothing"
    after = part(post("/api/stock/count", MANAGER, {"part_id": enough["part_id"], "on_hand": 0})["stock"], enough["part_id"])
    assert (after["on_hand"], after["status"]) == (0, "short") and after["short"] > 0
    assert any(f["part_id"] == enough["part_id"] for f in get("/api/precheck")["flagged"])
    assert get("/api/log")[0]["detail"]["by"] == "Leela Nair"


def test_the_old_request_is_the_parts_counters_to_cancel():
    day = ordered_ahead()
    assert todo(PARTS, "parts", "cancel_order") == []
    proposal = post("/api/late/replan", PARTS, {**item(day, *TENSIONER), "cannot_supply": True})
    option = proposal["options"][0]
    assert option["source_name"] != "Sister store North"
    post(f"/api/proposals/{proposal['id']}/approve", MANAGER, {"plan_version": proposal["plan_version"], "option": option["key"]})
    (cancel,) = todo(PARTS, "parts", "cancel_order")
    assert cancel["ro_id"] == "RO-1017" and "Sister store North" in cancel["text"] and option["source_name"] in cancel["text"]
    assert todo(MANAGER, "manager", "cancel_order") == [], "it waits on the parts counter, not the service manager"
    post(f"/api/notices/{cancel['notice_id']}/done", MANAGER, status=403)
    post(f"/api/notices/{cancel['notice_id']}/done", tech("Pooja"), status=403)
    post(f"/api/notices/{cancel['notice_id']}/done", PARTS)
    assert todo(PARTS, "parts", "cancel_order") == []
    decision = next(e for e in get("/api/log") if e["kind"] == "source_switched")
    assert [(n["kind"], n["done_min"]) for n in decision["notices"] if n["kind"] == "cancel_order"] == [("cancel_order", 150)]


def test_ordering_ahead_stays_within_the_limit(monkeypatch):
    monkeypatch.setattr(policy, "SPEND_LIMIT", 10)  # every quiet fix on the demo day costs $15
    fresh()
    check = get("/api/precheck", PARTS)
    assert (check["fixable_without_replan"], check["fix_cost"], check["over_limit"], check["over_limit_cost"], check["spend_limit"]) == (0, 0, 3, 45, 10)
    assert all(f["fix"]["over_limit"] for f in check["flagged"] if f["fix"])
    assert todo(PARTS, "parts", "order_ahead") == []
    assert post("/api/precheck/order", PARTS)["placed"] == [], "the parts counter orders nothing above the limit"
    post("/api/precheck/order", PARTS, {"above_limit": True}, status=403)
    (ask,) = todo(MANAGER, "manager", "approve_spend")
    assert (ask["count"], ask["cost"]) == (3, 45) and "$10" in ask["text"]
    assert len(post("/api/precheck/order", MANAGER, {"above_limit": True})["placed"]) == 3
    top = get("/api/log")[0]
    assert top["kind"] == "parts_ordered_ahead" and top["detail"]["by"] == "Leela Nair" and top["detail"]["total_cost"] == 45
    assert todo(MANAGER, "manager", "approve_spend") == []


def test_the_parts_check_counts_todays_spend():
    fresh()
    check = get("/api/precheck", PARTS)
    assert (check["fixable_without_replan"], check["fix_cost"], check["over_limit"], check["spend_limit"]) == (3, 45, 0, policy.SPEND_LIMIT)
    assert all(f["fix"]["over_limit"] is False for f in check["flagged"] if f["fix"])
    assert (check["ordered_today"], check["spent_today"]) == (0, 0)
    assert todo(MANAGER, "manager", "approve_spend") == []
    after = post("/api/precheck/order", PARTS)["precheck"]
    assert (after["ordered_today"], after["spent_today"]) == (3, 45)


def test_the_parts_counter_hears_a_part_arrive():
    day = ordered_ahead()
    owner = order(day, "RO-1017")["technician"]
    post("/api/requests/answer", tech(owner), {**item(day, *TENSIONER), "answer": "received"})
    heard = get("/api/feed", PARTS)["items"][0]
    assert (heard["kind"], heard["ro_id"]) == ("part_received", "RO-1017")
    post("/api/requests/answer", PARTS, {**item(get("/api/day"), *PADS_A), "answer": "received"})
    assert get("/api/feed", PARTS)["items"][0] == heard, "what the parts counter recorded itself is not news to it"
