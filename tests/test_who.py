"""Checks that each person gets their own: the server knows who is asking (spec 138). Run:  .venv/bin/python -m pytest -q"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402

client = TestClient(app_module.app)  # says nothing about who is asking: each request below does
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}


def tech(name):
    return {"X-Role": "technician", "X-Person": name}


POOJA, DIYA, MEERA = tech("Pooja"), tech("Diya"), tech("Meera")

# On the fresh day at 10:30 Pooja's RO-1013 has no water pump gasket kit. The recommended plan moves it to Bay 4 (Pooja)
# and RO-1024 to Bay 7 (Diya), and makes RO-1013's customer late. Meera's jobs are not touched.


def get(path, who, status=200, **params):
    r = client.get(path, headers=who, params=params or None)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, who, body=None, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def approved():
    """A fresh day with the recommended plan for RO-1013 approved by the manager. Returns the plan that was on the card."""
    post("/api/reset", MANAGER)
    proposal = post("/api/stalls", MANAGER, VENDOR)
    chosen = proposal["options"][0]
    post(f"/api/proposals/{proposal['id']}/approve", MANAGER, {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    return chosen


def request_of(ro_id, part_id):
    """Which order a reply is about, as the job shows it."""
    order = next(o for o in get("/api/day", MANAGER)["orders"] if o["id"] == ro_id)
    r = next(p["request"] for p in order["parts"] if p["part_id"] == part_id)
    return {"ro_id": ro_id, "part_id": part_id, "request_id": r["request_id"], "request_revision": r["revision"]}


def notices():
    """The open notices after the plan: Pooja's, Diya's and the one to tell the customer."""
    r = get("/api/roles", MANAGER)
    mine = {i["technician"]: i["notice_id"] for i in r["todo"]["technician"] if i["kind"] == "plan_changed"}
    customer = next(i["notice_id"] for i in r["todo"]["manager"] if i["kind"] == "tell_customer")
    return mine["Pooja"], mine["Diya"], customer


def test_nobody_gets_in_without_saying_who_they_are():
    post("/api/reset", MANAGER)
    for who in ({}, {"X-Role": "boss"}, {"X-Role": "technician"}, tech("Nobody"), {"X-Person": "Pooja"}):
        get("/api/day", who, status=401)
        get("/api/roles", who, status=401)
        post("/api/shortages", who, GASKET, status=401)
    assert get("/api/health", {})["ok"]
    people = get("/api/people", {})
    assert people["store"]["name"] and len(people["staff"]) == 2 and len(people["technicians"]) == 10
    assert "orders" not in people, "the sign-in page is sent names, not the day"


def test_a_technician_cannot_do_the_managers_work():
    post("/api/reset", MANAGER)
    proposal = post("/api/stalls", MANAGER, VENDOR)
    before = get("/api/day", MANAGER)
    approval = {"option": proposal["options"][0]["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]}
    for path, body in ((f"/api/proposals/{proposal['id']}/approve", approval), (f"/api/proposals/{proposal['id']}/dismiss", None),
                       (f"/api/proposals/{proposal['id']}/words", {"option": approval["option"]}), ("/api/stalls", VENDOR),
                       ("/api/clock", {"now_min": 300}), ("/api/reset", None), ("/api/precheck/order", None)):
        post(path, POOJA, body, status=403)
    for path in ("/api/log", "/api/today", "/api/customers", "/api/technicians", "/api/stock", "/api/precheck", f"/api/proposals/{proposal['id']}"):
        get(path, POOJA, status=403)
    assert get("/api/day", MANAGER) == before, "a refused request changes nothing"


def test_the_parts_counter_cannot_decide():
    post("/api/reset", MANAGER)
    proposal = post("/api/stalls", MANAGER, VENDOR)
    approval = {"option": proposal["options"][0]["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]}
    for path, body in ((f"/api/proposals/{proposal['id']}/approve", approval), (f"/api/proposals/{proposal['id']}/dismiss", None),
                       ("/api/stalls", VENDOR), ("/api/clock", {"now_min": 300}), ("/api/reset", None)):
        post(path, PARTS, body, status=403)
    for path in ("/api/log", "/api/today", "/api/customers", "/api/technicians"):
        get(path, PARTS, status=403)
    assert get(f"/api/proposals/{proposal['id']}", PARTS)["ro_id"] == "RO-1013", "the counter can read a drafted plan"
    get("/api/stock", PARTS)
    post(f"/api/proposals/{proposal['id']}/dismiss", MANAGER)
    assert "placed" in post("/api/precheck/order", PARTS), "ordering ahead is the counter's own work"


def test_a_technician_is_sent_only_their_own_jobs():
    post("/api/reset", MANAGER)
    whole = get("/api/day", MANAGER)
    r = client.get("/api/day", headers=POOJA)
    hers = r.json()
    assert hers["orders"] and all(o["technician"] == "Pooja" for o in hers["orders"])
    assert [o["id"] for o in hers["orders"]] == [o["id"] for o in whole["orders"] if o["technician"] == "Pooja"]
    assert all(s["technician"] == "Pooja" for s in hers["segments"]) and hers["open_proposal_id"] is None
    assert hers["summary"]["orders"] == len(hers["orders"])
    for o in whole["orders"]:
        if o["technician"] != "Pooja":
            assert o["customer"] not in r.text and o["id"] not in r.text, f"{o['id']} is not Pooja's to see"
    assert len(hers["technicians"]) == 10 and hers["store"] == whole["store"], "the shop's people and name are still there"
    assert len(get("/api/day", PARTS)["orders"]) == len(whole["orders"]), "the parts counter sees every job"


def test_a_technician_is_told_only_about_their_own_stall():
    post("/api/reset", MANAGER)
    post("/api/stalls", MANAGER, VENDOR)
    pooja, meera = get("/api/roles", POOJA), get("/api/roles", MEERA)
    assert pooja["journey"]["ro_id"] == "RO-1013" and pooja["journey"]["says"].startswith("Your job RO-1013")
    assert meera["journey"]["ro_id"] != "RO-1013" and "RO-1013" not in json.dumps(meera)
    approved()
    for name, who in (("Pooja", POOJA), ("Diya", DIYA), ("Meera", MEERA)):
        r = get("/api/roles", who)
        assert r["todo"]["manager"] == [] and r["todo"]["parts"] == []
        assert all(i["technician"] == name for i in r["todo"]["technician"] + r["unseen"] + r["later"])
        assert ("plan_changed" in [i["kind"] for i in r["todo"]["technician"]]) == (name != "Meera")
    pooja = get("/api/roles", POOJA)["journey"]
    assert pooja["step"] == 3 and "your job RO-1013" in pooja["says"]
    assert "RO-1013" not in json.dumps(get("/api/roles", MEERA))
    assert get("/api/roles", MANAGER)["journey"]["ro_id"] == "RO-1013", "the manager still follows the stall"


def test_a_notice_is_marked_by_the_person_it_is_for():
    approved()
    poojas, diyas, customers = notices()
    for who, notice in ((DIYA, poojas), (MANAGER, poojas), (PARTS, poojas), (POOJA, customers), (PARTS, customers), (POOJA, diyas)):
        post(f"/api/notices/{notice}/done", who, status=403)
    assert set(notices()) == {poojas, diyas, customers}, "nothing was marked"
    post(f"/api/notices/{poojas}/done", POOJA)
    post(f"/api/notices/{customers}/done", MANAGER)
    r = get("/api/roles", MANAGER)
    assert [i["notice_id"] for i in r["unseen"]] == [diyas] and not [i for i in r["todo"]["manager"] if i["kind"] == "tell_customer"]
    post("/api/notices/999999/done", MANAGER, status=404)


def test_a_technician_says_it_is_here_only_for_their_own_job():
    approved()
    ref = request_of("RO-1013", "WTR-GSK")
    post("/api/requests/answer", MEERA, {**ref, "answer": "received"}, status=403)
    post("/api/requests/answer", POOJA, {**ref, "answer": "confirmed"}, status=403)
    post("/api/late/confirm", POOJA, {**ref, "arrives_min": 215}, status=403)
    post("/api/late/replan", POOJA, {**ref, "arrives_min": 300}, status=403)
    assert request_of("RO-1013", "WTR-GSK") == ref, "nothing was recorded"
    post("/api/requests/answer", PARTS, {**ref, "answer": "confirmed"})
    ref = request_of("RO-1013", "WTR-GSK")
    day = post("/api/requests/answer", POOJA, {**ref, "answer": "received"})["day"]
    assert all(o["technician"] == "Pooja" for o in day["orders"]), "the answer carries her own day"
    part = next(p for o in day["orders"] if o["id"] == "RO-1013" for p in o["parts"] if p["part_id"] == "WTR-GSK")
    assert part["request"]["state"] == "received"


def test_a_person_reads_only_their_own_bell():
    approved()
    assert [i["kind"] for i in get("/api/feed", POOJA)["items"]] == ["plan_changed", "morning_plan"]
    assert get("/api/feed", POOJA, role="technician", technician="Pooja") == get("/api/feed", POOJA)
    get("/api/feed", POOJA, status=403, role="manager")
    get("/api/feed", POOJA, status=403, role="technician", technician="Diya")
    get("/api/feed", PARTS, status=403, role="manager")
    get("/api/feed", MANAGER, status=403, role="technician", technician="Pooja")
    assert "order_placed" in [i["kind"] for i in get("/api/feed", PARTS)["items"]]
    assert "plan_approved" in [i["kind"] for i in get("/api/feed", MANAGER)["items"]]


def test_a_technician_speaks_only_as_themselves():
    post("/api/reset", MANAGER)
    note = "no gasket kit in the bin"
    as_pooja = post("/api/intake", POOJA, {"text": note, "speaker": "Pooja"})
    assert as_pooja["ro_id"] == "RO-1013"
    assert post("/api/intake", POOJA, {"text": note, "speaker": "Meera"}) == as_pooja, "the screen's own technician is the speaker"
    assert post("/api/intake", POOJA, {"text": note}) == as_pooja


def test_the_parts_counter_is_sent_no_customer_messages():
    approved()
    whole = get("/api/roles", MANAGER)
    message = next(i for i in whole["todo"]["manager"] if i["kind"] == "tell_customer")
    r = client.get("/api/roles", headers=PARTS)
    counter = r.json()
    assert counter["todo"]["manager"] == [] and counter["todo"]["technician"] == [] and counter["unseen"] == []
    assert message["text"] not in r.text
    assert counter["todo"]["parts"] == whole["todo"]["parts"] and counter["journey"] == whole["journey"]


def test_the_log_names_who_did_it():
    post("/api/reset", MANAGER)
    post("/api/shortages", POOJA, GASKET)
    post("/api/shortages/review", PARTS, {**GASKET, "answer": "different_quote"})
    proposal = post("/api/stalls", MANAGER, VENDOR)
    chosen = proposal["options"][0]
    post(f"/api/proposals/{proposal['id']}/approve", MANAGER, {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    post("/api/requests/answer", PARTS, {**request_of("RO-1013", "WTR-GSK"), "answer": "received"})
    by = {e["kind"]: e["detail"] for e in get("/api/log", MANAGER)}
    assert by["shortage_reported"]["by"] == "Pooja Rao" and by["shortage_reported"]["technician"] == "Pooja"
    assert by["stall_resolved"]["by"] == "Leela Nair" and by["stall_resolved"]["decided_by"] == "manager"
    assert by["request_answered"]["by"] == "Jaya Bose"
    post("/api/reset", MANAGER)
    post("/api/shortages", PARTS, GASKET)
    assert get("/api/log", MANAGER)[0]["detail"]["by"] == "Jaya Bose", "the counter can report a part missing too"
