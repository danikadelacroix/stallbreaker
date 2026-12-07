"""Parts-counter routing for technician reports (spec 148)."""
import pytest

from test_parts_day import MANAGER, PARTS, app_module, fresh, get, post, tech

from backend import db

GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
REVIEW = "/api/shortages/review"


def tasks(role):
    headers = PARTS if role == "parts" else MANAGER
    return get("/api/roles", headers)["todo"][role]


@pytest.mark.parametrize("quote, reason", [
    ({"answer": "cannot_supply"}, "cannot supply"),
    ({"answer": "confirmed"}, "spending limit"),
    ({"answer": "different_quote"}, "different price or delivery time"),
    ({"answer": "confirmed", "cost": 10, "lead_minutes": 900}, "schedule change"),
])
def test_technician_reports_go_to_parts_and_exceptions_go_to_manager(quote, reason):
    fresh()
    post("/api/shortages", tech("Pooja"), GASKET)
    assert any(t["kind"] == "review_shortage" and t["ro_id"] == GASKET["ro_id"] for t in tasks("parts"))
    assert not any(t["ro_id"] == GASKET["ro_id"] for t in tasks("manager"))
    post("/api/stalls", MANAGER, GASKET, status=409)
    post(REVIEW, tech("Pooja"), {**GASKET, **quote}, status=403)
    result = post(REVIEW, PARTS, {**GASKET, **quote})
    assert not result["ordered"] and reason in result["reason"]
    assert not any(t["kind"] == "review_shortage" for t in tasks("parts"))
    assert any(t["ro_id"] == GASKET["ro_id"] and reason in t["text"] for t in tasks("manager"))
    if quote["answer"] == "cannot_supply":
        proposal = post("/api/stalls", MANAGER, GASKET)
        assert not next(s for s in proposal["sources"] if s["id"] == "vendor")["available"]
        assert all(o["source_id"] != "vendor" for o in proposal["options"])


def test_parts_counter_can_record_safe_confirmed_vendor_order_without_manager(monkeypatch):
    conn = db.connect(":memory:")
    monkeypatch.setattr(app_module, "_shared", {"main": conn})
    day = fresh()
    order = next(
        o for o in day["orders"] if o["status"] == "scheduled" and o["start_min"] > day["now_min"] + 1 and o["parts"]
    )
    report = {"ro_id": order["id"], "part_id": order["parts"][0]["part_id"]}
    post("/api/shortages", tech(order["technician"]), report)
    result = post(REVIEW, PARTS, {**report, "answer": "confirmed", "cost": 10, "lead_minutes": 1})
    assert result["ordered"], result
    updated = next(o for o in result["day"]["orders"] if o["id"] == order["id"])
    assert (updated["start_min"], updated["bay"], updated["technician"]) == (order["start_min"], order["bay"], order["technician"])
    request = next(p["request"] for p in updated["parts"] if p["part_id"] == report["part_id"])
    assert request["state"] == "confirmed" and request["source_name"] == "Local vendor"
    assert get("/api/log")[0]["detail"]["decided_by"] == "parts"
    post(REVIEW, PARTS, {**report, "answer": "confirmed", "cost": 10, "lead_minutes": 1}, status=409)
