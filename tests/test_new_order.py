"""Checks for a new repair order, and when it can be ready (spec 142). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402
from backend.seed import JOB_TYPES  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}
NEEDS = {code: (skill, kinds) for code, _d, _m, skill, kinds, _kit, _w in JOB_TYPES}  # what each job type asks of a technician and a bay
CLOSE = 600  # 18:00


def tech(name):
    return {"X-Role": "technician", "X-Person": name}


def get(path, who=MANAGER, status=200, **params):
    r = client.get(path, headers=who, params=params or None)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, who=MANAGER, body=None, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def fresh():
    post("/api/reset")
    return get("/api/day")


def quote(code, who=MANAGER, status=200, **more):
    return get("/api/orders/quote", who, status, job_code=code, **more)


def add(code, promise, who=MANAGER, status=200, customer="Asha Thomas", vehicle="2021 Toyota Camry"):
    return post("/api/orders", who, {"customer": customer, "vehicle": vehicle, "job_code": code, "promise_min": promise}, status)


def order(day, ro_id):
    return next(o for o in day["orders"] if o["id"] == ro_id)


def busy(day):
    """When each technician and each bay is taken: {name: [(start, end, what)]}, from the orders and from stalled cars."""
    taken = {}
    for o in day["orders"]:
        for who in (o["technician"], o["bay"]):
            taken.setdefault(who, []).append((o["start_min"], o["end_min"], o["id"]))
    for s in day["segments"]:
        for who in ((s["technician"], s["bay"]) if s["kind"] == "done" else (s["bay"],)):
            taken.setdefault(who, []).append((s["start_min"], s["end_min"], f"{s['ro_id']} {s['kind']}"))
    return taken


def is_free(taken, who, start, end):
    return all(e <= start or s >= end for s, e, _ in taken.get(who, []))


def booked_twice(day):
    out = []
    for who, spans in busy(day).items():
        spans.sort()
        out += [(who, a[2], b[2]) for a, b in zip(spans, spans[1:]) if a[1] > b[0]]
    return out


def can_do(day, code):
    skill, kinds = NEEDS[code]
    return ([t["id"] for t in day["technicians"] if skill in t["skills"]], [b["id"] for b in day["bays"] if b["kind"] in kinds])


def test_the_quote_is_a_free_technician_and_bay():
    day = fresh()
    types = get("/api/job-types")
    assert [t["code"] for t in types] == [jt[0] for jt in JOB_TYPES] and all(t["minutes"] > 0 and t["description"] for t in types)
    assert next(t for t in types if t["code"] == "PADS")["parts"] == [{"part_id": "BRK-PAD-F", "name": "Front brake pad set", "qty": 1}]
    taken, before = busy(day), (day, get("/api/log"), get("/api/roles"))
    for t in types:
        q = quote(t["code"])
        techs, bays = can_do(day, t["code"])
        assert q["technician"] in techs and q["bay"] in bays, t["code"]
        assert q["start_min"] >= day["now_min"] and q["ready_min"] == q["start_min"] + t["minutes"] == q["start_min"] + q["minutes"]
        assert is_free(taken, q["technician"], q["start_min"], q["ready_min"]) and is_free(taken, q["bay"], q["start_min"], q["ready_min"]), t["code"]
        assert q["technician_name"].startswith(q["technician"]) and q["description"] == t["description"] and q["late_min"] is None
    assert (get("/api/day"), get("/api/log"), get("/api/roles")) == before, "asking changes nothing"


def test_no_earlier_place_is_free():
    day = fresh()
    taken = busy(day)
    for code in NEEDS:
        q = quote(code)
        techs, bays = can_do(day, code)
        for start in range(day["now_min"], q["start_min"]):
            end = start + q["minutes"]
            assert not (any(is_free(taken, t, start, end) for t in techs) and any(is_free(taken, b, start, end) for b in bays)), f"{code} could start at {start}"


def test_an_order_is_added_where_the_quote_said():
    before = fresh()
    q = quote("OIL")
    got = add("OIL", q["ready_min"] + 60)
    new, after = got["order"], got["day"]
    assert new["ro_id"] == "RO-1041" and {k: new[k] for k in ("start_min", "ready_min", "technician", "bay")} == {k: q[k] for k in ("start_min", "ready_min", "technician", "bay")}
    o = order(after, "RO-1041")
    assert (o["customer"], o["vehicle"], o["description"], o["minutes"]) == ("Asha Thomas", "2021 Toyota Camry", "Oil service", 45)
    assert (o["start_min"], o["end_min"], o["technician"], o["bay"], o["promise_min"]) == (q["start_min"], q["ready_min"], q["technician"], q["bay"], q["ready_min"] + 60)
    assert o["status"] == "scheduled" and o["late"] is False and [p["part_id"] for p in o["parts"]] == ["OIL-5W30", "OIL-FLT"]
    assert [x for x in after["orders"] if x["id"] != "RO-1041"] == before["orders"], "no other job moves or changes"
    assert after["plan_version"] > before["plan_version"] and after["summary"]["orders"] == 41
    top = get("/api/log")[0]
    assert top["kind"] == "order_added" and top["detail"]["by"] == "Leela Nair"
    assert {k: top["detail"][k] for k in ("ro_id", "customer", "technician", "bay", "start_min", "end_min")} == {
        "ro_id": "RO-1041", "customer": "Asha Thomas", "technician": q["technician"], "bay": q["bay"], "start_min": q["start_min"], "end_min": q["ready_min"]}
    theirs = tech(q["technician"])
    assert "RO-1041" in [x["id"] for x in get("/api/day", theirs)["orders"]]
    heard = get("/api/feed", theirs)["items"][0]
    assert (heard["kind"], heard["ro_id"], heard["page"]) == ("order_added", "RO-1041", "jobs") and "New job for you" in heard["text"]
    other = next(t["id"] for t in after["technicians"] if t["id"] != q["technician"])
    assert all(i["kind"] != "order_added" for i in get("/api/feed", tech(other))["items"])
    assert any(c["ro_id"] == "RO-1041" and c["customer"] == "Asha Thomas" for c in get("/api/customers")["customers"])
    assert add("OIL", CLOSE)["order"]["ro_id"] == "RO-1042"


def test_nobody_is_booked_twice():
    day = fresh()
    assert booked_twice(day) == []
    added = 0
    for code in ("OIL", "PADS", "WPUMP", "ALIGN", "DIAG", "TBELT", "OIL", "ROTOR", "AC", "BATT"):
        if quote(code)["ready_min"] is not None:
            day = add(code, CLOSE)["day"]
            added += 1
    assert added >= 5 and len(day["orders"]) == 40 + added
    assert booked_twice(day) == []
    assert all(o["start_min"] >= 150 and o["end_min"] <= CLOSE for o in day["orders"][40:])


def test_a_new_order_does_not_take_an_earlier_orders_part():
    day = fresh()
    stock = {p["part_id"]: p for p in get("/api/stock")["parts"]}
    found = None
    for t in get("/api/job-types"):
        q = quote(t["code"])
        for p in t["parts"]:
            later = [o["id"] for o in day["orders"] if o["status"] == "scheduled" and o["start_min"] > q["start_min"] and any(n["part_id"] == p["part_id"] for n in o["parts"])]
            if later and found is None:
                found = (t["code"], p["part_id"], p["name"])
    assert found, "the day has a job type with a part that a later job is counting on"
    code, part_id, name = found
    s = stock[part_id]
    post("/api/stock/count", PARTS, {"part_id": part_id, "on_hand": s["on_hand"] + s["short"] - s["spare"]})  # exactly enough for the jobs planned, none to spare
    before = get("/api/day")
    needing = lambda d: {o["id"]: n["shortfall"] for o in d["orders"] for n in o["parts"] if n["part_id"] == part_id}
    assert set(needing(before).values()) == {None}
    q = quote(code)
    assert {"part_id": part_id, "name": name} in q["short"]
    after = add(code, CLOSE)["day"]
    now = needing(after)
    assert now.pop("RO-1041") is not None, "the new order is the one left short"
    assert now == needing(before), "every earlier order keeps its part"
    heard = get("/api/feed", PARTS)["items"][0]
    assert (heard["kind"], heard["ro_id"]) == ("order_added", "RO-1041") and name.lower() in heard["text"].lower()
    assert get("/api/log")[0]["detail"]["short"] == q["short"]


def test_an_early_promise_is_late_from_the_start():
    fresh()
    ready = quote("PADS")["ready_min"]
    q = quote("PADS", promise_min=ready - 30)
    assert (q["promise_min"], q["late_min"]) == (ready - 30, 30)
    assert quote("PADS", promise_min=ready)["late_min"] == 0
    day = add("PADS", ready - 30)["day"]
    o = order(day, "RO-1041")
    assert o["late"] is True and o["promise_min"] == ready - 30 and o["end_min"] == ready
    assert next(c for c in get("/api/customers")["customers"] if c["ro_id"] == "RO-1041")["late_min"] == 30


def test_a_bad_order_is_refused():
    day = fresh()
    log = get("/api/log")
    add("OIL", day["now_min"] - 5, status=422)
    add("NOPE", CLOSE, status=422)
    add("OIL", CLOSE, status=422, customer="   ")
    add("OIL", CLOSE, status=422, vehicle="")
    add("OIL", CLOSE, status=422, customer="x" * 81)
    quote("NOPE", status=422)
    for who in (PARTS, tech("Pooja")):
        add("OIL", CLOSE, who, status=403)
        quote("OIL", who, status=403)
        get("/api/job-types", who, status=403)
    assert get("/api/day") == day and get("/api/log") == log, "a refused order keeps nothing"
    post("/api/clock", MANAGER, {"now_min": 570})  # 17:30: a three-hour job cannot finish today
    q = quote("WPUMP")
    assert (q["start_min"], q["ready_min"], q["technician"], q["bay"]) == (None, None, None, None)
    late = get("/api/day")
    assert "18:00" in add("WPUMP", CLOSE, status=409)["detail"]
    assert get("/api/day") == late


def test_the_next_plan_includes_the_new_order():
    fresh()
    add("PADS", CLOSE)
    proposal = post("/api/stalls", MANAGER, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    chosen = proposal["options"][0]
    post(f"/api/proposals/{proposal['id']}/approve", MANAGER, {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    day = get("/api/day")
    o = order(day, "RO-1041")
    assert o["start_min"] is not None and o["end_min"] - o["start_min"] == 90 and o["technician"] and o["bay"]
    assert booked_twice(day) == [], "the new plan was made with the new order in it"
