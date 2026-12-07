"""Checks that what one person records reaches the next, and that screens say the same thing (spec 147). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}  # the Explorer in Bay 7, due to start at 10:30 with no gasket kit


def tech(name):
    return {"X-Role": "technician", "X-Person": name}


def get(path, who=MANAGER):
    r = client.get(path, headers=who)
    assert r.status_code == 200, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, body=None, who=MANAGER, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def todo(role, kind, who=None):
    return [i for i in get("/api/roles", who or (MANAGER if role == "manager" else PARTS))["todo"][role] if i["kind"] == kind]


def request_of(ro_id, part_id=None):
    """The order for a part of a job as it stands now: (part id, request)."""
    o = next(o for o in get("/api/day")["orders"] if o["id"] == ro_id)
    p = next(p for p in o["parts"] if p["request"] and (part_id is None or p["part_id"] == part_id))
    return p["part_id"], p["request"]


def ref(ro_id, part_id=None, **more):
    part, r = request_of(ro_id, part_id)
    return {"ro_id": ro_id, "part_id": part, "request_id": r["request_id"], "request_revision": r["revision"], **more}


def morning():
    """10:30, with every part that can come in time ordered ahead by the parts counter, and the gasket kit's plan approved."""
    post("/api/reset")
    post("/api/clock", {"now_min": 150})
    placed = post("/api/precheck/order", None, PARTS)["placed"]
    assert placed, "the demo day has parts to order ahead"
    proposal = post("/api/stalls", GASKET)
    post(f"/api/proposals/{proposal['id']}/approve", {"option": proposal["options"][0]["key"], "plan_version": proposal["plan_version"], "ro_id": "RO-1013"})
    return placed


def a_part_that_breaks_the_plan_when_late(placed):
    """One of the parts ordered ahead, and a new time for it that its job cannot absorb."""
    for p in placed:
        o = next(o for o in get("/api/day")["orders"] if o["id"] == p["ro_id"])
        at = o["start_min"] + 60
        if not post("/api/late/check", ref(p["ro_id"], arrives_min=at), PARTS)["holds"]:
            return p["ro_id"], request_of(p["ro_id"])[0], at
    raise AssertionError("no part ordered ahead breaks its plan when an hour late")


def test_a_late_time_outlives_its_plans():
    """A1: the source's new time stays with the service manager after the plans drawn up for it are overtaken."""
    ro, part, at = a_part_that_breaks_the_plan_when_late(morning())
    post("/api/late/replan", ref(ro, part, arrives_min=at), PARTS)
    assert [i["ro_id"] for i in todo("manager", "decide")] == [ro]

    post("/api/requests/answer", ref("RO-1013", answer="received"), PARTS)  # another part comes in: the day moves on
    assert todo("manager", "decide") == [], "the plans were drawn up for a day that has changed"
    waiting = todo("manager", "late_part")
    assert [(i["ro_id"], i["part_id"], i["why"], i["arrives_min"]) for i in waiting] == [(ro, part, "new_time", at)]
    assert request_of(ro, part)[1]["said"]["arrives_min"] == at, "the parts counter still sees the time it recorded"
    assert [i["ro_id"] for i in todo("parts", "with_manager")] == [ro]
    assert ro not in [i["ro_id"] for i in todo("parts", "confirm") + todo("parts", "chase")]

    again = post("/api/late/replan", ref(ro, part, arrives_min=at))  # the service manager opens it from the list
    post(f"/api/proposals/{again['id']}/approve", {"option": again["options"][0]["key"], "plan_version": again["plan_version"], "ro_id": ro})
    assert todo("manager", "late_part") == [] and todo("parts", "with_manager") == []
    assert request_of(ro)[1]["said"] is None


def test_a_refusal_is_not_wiped_by_a_stale_button():
    """A2: after "cannot supply", "They confirmed" is refused and the decision stays open."""
    ro, part, _ = a_part_that_breaks_the_plan_when_late(morning())
    post("/api/late/replan", ref(ro, part, cannot_supply=True), PARTS)
    refused = post("/api/requests/answer", ref(ro, part, answer="confirmed"), PARTS, status=409)
    assert "cannot supply" in refused["detail"] and "service manager" in refused["detail"]
    assert [i["ro_id"] for i in todo("manager", "decide")] == [ro], "the service manager's decision is still open"
    assert request_of(ro, part)[1]["state"] == "requested"

    post("/api/requests/answer", ref(ro, part, answer="received"), PARTS)  # it turned up after all: that is always true to say
    assert todo("manager", "decide") == [] and todo("manager", "late_part") == []


def test_the_opening_screens_agree():
    """A5: the bell, Today and Customers describe the untouched day in words that do not contradict each other."""
    post("/api/reset")
    post("/api/clock", {"now_min": 150})
    today = get("/api/today")
    at_risk = [w for w in today["watch"] if w["state"] == "at_risk"]
    assert today["promises"]["at_risk"] == len(at_risk) > 0
    assert all(w["whose"] for w in at_risk), "every promise at risk says who has it"
    stock = {p["part_id"]: p for p in get("/api/stock")["parts"]}
    for w in at_risk:
        o = next(o for o in get("/api/day")["orders"] if o["id"] == w["ro_id"])
        short = next(p for p in o["parts"] if p["shortfall"])
        if stock[short["part_id"]]["on_hand"] > 0:
            assert not w["why"].startswith("No "), f"{w['ro_id']}: the shelf has this part, so Today must not say it has none"
    morning_line = next(i for i in get("/api/feed")["items"] if i["kind"] == "morning_plan")["text"]
    assert "every promise met" not in morning_line
    rows = {c["ro_id"]: c for c in get("/api/customers")["customers"]}
    assert all(rows[w["ro_id"]]["short_of_part"] for w in at_risk), "Customers marks the same cars Today calls at risk"


def test_a_plan_made_ahead_is_not_called_a_report():
    """A12: only a part somebody reported is said to have been reported, and at the time it was."""
    post("/api/reset")
    post("/api/clock", {"now_min": 150})
    ahead = post("/api/stalls", GASKET)
    assert ahead["reported_min"] is None
    assert "reported missing" not in todo("manager", "decide")[0]["text"]
    post(f"/api/proposals/{ahead['id']}/dismiss")

    post("/api/reset")
    post("/api/clock", {"now_min": 150})
    post("/api/shortages", GASKET, tech("Pooja"))
    post("/api/shortages/review", {**GASKET, "answer": "different_quote"}, PARTS)
    post("/api/clock", {"now_min": 165})
    told = post("/api/stalls", GASKET)
    assert told["reported_min"] == 150, "the time it was reported, not the time the plans were drawn up"
    assert "reported missing at 10:30" in todo("manager", "decide")[0]["text"]


def test_only_a_started_job_runs_over():
    """A14: "Running over" is refused for a job nobody has started."""
    post("/api/reset")
    post("/api/clock", {"now_min": 150})
    over = {"ro_id": "RO-1014", "what": "over", "minutes": 15}
    refused = post("/api/notes/flag", over, tech("Riya"), status=409)
    assert "not been started" in refused["detail"]
    post("/api/jobs/RO-1014/start", None, tech("Riya"))
    post("/api/notes/flag", over, tech("Riya"))
