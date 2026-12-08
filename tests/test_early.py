"""Checks for a new time said in plain words, and a part that comes early (spec 146). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, intake, llm  # noqa: E402

from supplier_events import supplier_event  # noqa: E402
from test_intake import StandIn, scored  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}  # the Explorer in Bay 7, due to start at 10:30 with no gasket kit
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)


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


def clock(to):
    post("/api/clock", {"now_min": to})


def order(ro_id):
    return next(o for o in get("/api/day")["orders"] if o["id"] == ro_id)


def ends():
    return {o["id"]: o["end_min"] for o in get("/api/day")["orders"]}


def read(text, who=MANAGER):
    return post("/api/intake", {"text": text}, who)


def kit_ordered(at=150):
    """The gasket kit for RO-1013 is missing and the first plan is approved: the kit is on its way, and the job waits for it."""
    post("/api/reset")
    clock(at)
    proposal = post("/api/stalls", VENDOR)
    chosen = proposal["options"][0]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": "RO-1013"})
    return chosen


def kit_is_here(who=PARTS):
    client.headers.update(who)  # supplier_event reads the day as whoever is asking
    try:
        r = supplier_event(client, "/api/requests/answer", {**GASKET, "answer": "received"})
    finally:
        for name in who:
            client.headers.pop(name, None)
    assert r.status_code == 200, r.text


def offers(who=MANAGER):
    todo = get("/api/roles", who)["todo"]
    return [i for i in todo["manager"] + todo["parts"] + todo["technician"] if i["kind"] == "move_up"]


def late(got):
    return got["kind"], got["ro_id"], got["part_id"], got["arrives_min"]


# A new time said in plain words (rules 1 to 6)

def test_a_delay_given_as_a_length(monkeypatch, tmp_path):
    due = kit_ordered()["arrives_min"]
    assert due == 210, "the local vendor's kit is due at 11:30"
    for note, minutes in (("vendor called, gasket kit will be an hour late", 60), ("gasket kit for 1013 delayed 45 minutes", 45),
                          ("RO-1013 gasket kit is running half an hour behind", 30), ("the gasket kit for 1013 is delayed by an hour and a half", 90),
                          ("local vendor: gasket kit 2 hrs late", 120)):
        got = read(note)
        assert late(got) == ("late_part", "RO-1013", "WTR-GSK", due + minutes), f"{note}: {got}"
        assert got["read_by"] == "rules"
    # A model that answers with the time the kit was already due does not get the last word (rule 4).
    scored(monkeypatch, tmp_path, "stand-in", 40)
    note = "vendor called, gasket kit will be an hour late"
    answer = {"kind": "late_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_clock": "11:30", "quote": "gasket kit will be an hour late"}
    monkeypatch.setattr(llm, "reader", lambda: StandIn(answer))
    got = read(note)
    assert got["read_by"] == "model: stand-in" and late(got) == ("late_part", "RO-1013", "WTR-GSK", due + 60)
    # A clock time in the note is the model's to read, as before.
    monkeypatch.setattr(llm, "reader", lambda: StandIn({**answer, "arrives_clock": "12:45", "quote": "now 12:45"}))
    assert read("vendor called, gasket kit is late, now 12:45")["arrives_min"] == 285


def test_in_an_hour_counts_from_now():
    kit_ordered()
    clock(180)
    assert late(read("local vendor says the gasket kit will get here in an hour")) == ("late_part", "RO-1013", "WTR-GSK", 240)
    assert late(read("gasket kit for 1013 needs another 45 minutes")) == ("late_part", "RO-1013", "WTR-GSK", 225)


def test_a_length_alone_is_not_a_delay():
    kit_ordered()
    for note in ("1013 gasket kit, the job takes 2 hours", "gasket kit for 1013, been waiting an hour", "1013 gasket kit ordered an hour ago"):
        got = read(note)
        assert got["kind"] != "late_part", f"{note}: {got}"


def test_a_new_time_with_no_repair_order():
    kit_ordered()
    got = read("local vendor says the gasket kit comes at 12:30 now", PARTS)
    assert late(got) == ("late_part", "RO-1013", "WTR-GSK", 270) and got["source_name"] == "Local vendor"
    assert read("no gasket kit for the explorer, customer is back at 2pm")["kind"] != "late_part", "a time about something else is not the part's"
    assert read("sister store north says the gasket kit comes at 12:30 now")["kind"] == "unclear", "it was not ordered from there"


def test_two_parts_that_fit_ask_for_the_number():
    post("/api/reset")
    clock(180)
    day = post("/api/precheck/order")["day"]  # brake pads for RO-1035 and RO-1040 are both on their way from Sister store East
    pads = {o["id"]: next(p["request"] for p in o["parts"] if p["part_id"] == "BRK-PAD-F") for o in day["orders"] if o["id"] in ("RO-1035", "RO-1040")}
    assert len(pads) == 2 and all(r and r["state"] != "received" for r in pads.values())
    got = read("east called, the brake pads are delayed an hour")
    assert got["kind"] == "unclear" and "repair order number" in got["why_unclear"]
    got = read("east called, the brake pads for 1035 are delayed an hour")
    assert late(got) == ("late_part", "RO-1035", "BRK-PAD-F", pads["RO-1035"]["arrives_min"] + 60)
    owner = next(o["technician"] for o in day["orders"] if o["id"] == "RO-1040")
    got = read("the brake pads are delayed an hour", tech(owner))
    assert late(got) == ("late_part", "RO-1040", "BRK-PAD-F", pads["RO-1040"]["arrives_min"] + 60)


# A part that comes early (rules 7 to 12)

def test_an_early_part_is_offered_not_applied():
    kit_ordered()
    waiting = order("RO-1013")
    assert (waiting["start_min"], waiting["end_min"]) == (210, 390) and waiting["end_min"] > waiting["promise_min"]
    assert offers() == []
    kit_is_here()
    assert order("RO-1013")["start_min"] == 210, "nothing moves until the service manager says so"
    (offer,) = offers()
    assert offer["ro_id"] == "RO-1013" and offer["start_min"] == 150 and offer["was_end_min"] == 390
    assert offer["end_min"] == 330 <= waiting["promise_min"], "back where it started: ready by its promise"
    assert "10:30" in offer["text"] and "13:30" in offer["text"] and "gasket kit" in offer["text"]
    assert all(m["ro_id"] != "RO-1013" and m["ro_id"] in offer["text"] for m in offer["moves"])
    assert offers(PARTS) == [] and offers(tech("Pooja")) == []


def test_move_it_up():
    kit_ordered()
    kit_is_here()
    before, (offer,) = ends(), offers()
    moved = post("/api/jobs/RO-1013/move-up")
    job = order("RO-1013")
    assert (job["start_min"], job["end_min"], job["technician"]) == (150, 330, "Pooja"), "the job keeps its technician"
    assert job["bay"] == offer["bay"] and moved["moved"] == ["RO-1013"] + [m["ro_id"] for m in offer["moves"]]
    after = ends()
    assert all(after[ro] <= before[ro] for ro in before), "no other job ends later"
    assert offers() == []
    entry = [e for e in get("/api/log") if e["kind"] == "moved_up"][-1]
    assert entry["detail"]["ro_id"] == "RO-1013" and entry["detail"]["by"] and entry["detail"]["start_min"] == 150
    mine = [i for i in get("/api/roles", tech("Pooja"))["todo"]["technician"] if i["kind"] == "plan_changed" and i["ro_id"] == "RO-1013"]
    assert len(mine) == 1 and "10:30" in mine[0]["text"], "one notice, with the new time, in place of the one not seen yet"
    post("/api/jobs/RO-1013/start", who=tech("Pooja"))


def test_who_may_move_it_up():
    kit_ordered()
    post("/api/jobs/RO-1013/move-up", status=409)  # the kit is not here: there is nothing to move up
    kit_is_here()
    post("/api/jobs/RO-1013/move-up", who=tech("Pooja"), status=403)
    post("/api/jobs/RO-1013/move-up", who=PARTS, status=403)
    assert order("RO-1013")["start_min"] == 210
    post("/api/jobs/RO-1013/move-up")
    plan = get("/api/day")["orders"]
    post("/api/jobs/RO-1013/move-up", status=409)
    assert get("/api/day")["orders"] == plan
    post("/api/jobs/RO-9999/move-up", status=409)


def test_the_offer_goes_when_it_is_no_use():
    kit_ordered()
    kit_is_here()
    clock(180)  # half an hour on, Bay 7 is no longer free for long enough: the best left is ten minutes sooner
    (offer,) = offers()
    assert offer["start_min"] == 200 and offer["end_min"] == 380 < offer["was_end_min"] and "11:20" in offer["text"]
    clock(210)  # its planned start is here
    assert offers() == []
    post("/api/jobs/RO-1013/move-up", status=409)


def test_the_customer_message_follows_the_move():
    to_tell = lambda: [i for i in get("/api/roles")["todo"]["manager"] if i["kind"] == "tell_customer" and i["ro_id"] == "RO-1013"]
    kit_ordered()
    assert len(to_tell()) == 1 and "14:30" in to_tell()[0]["text"]
    kit_is_here()
    post("/api/jobs/RO-1013/move-up")
    assert to_tell() == [], "the car is ready by its promise again: there is nothing to tell"
    kit_ordered()
    post(f"/api/notices/{to_tell()[0]['notice_id']}/done")  # the customer has been told 14:30
    kit_is_here()
    post("/api/jobs/RO-1013/move-up")
    (again,) = to_tell()
    assert "13:30" in again["text"] and "14:30" not in again["text"] and again["written_by"] == "fixed wording"


def test_a_car_waiting_in_its_bay_goes_on_early():
    chosen = kit_ordered(at=180)  # the car has been on the lift since 10:30
    waiting = order("RO-1013")
    assert chosen.get("bay_decision") == "hold" and waiting["start_min"] == 240 and waiting["bay"] == "Bay 7"
    kit_is_here()
    (offer,) = offers()
    assert offer["start_min"] == 180 and offer["bay"] == "Bay 7" and offer["end_min"] == waiting["end_min"] - 60
    before = ends()
    post("/api/jobs/RO-1013/move-up")
    job, day = order("RO-1013"), get("/api/day")
    assert (job["start_min"], job["bay"], job["technician"]) == (180, "Bay 7", "Pooja")
    assert all(s["end_min"] <= 180 for s in day["segments"] if s["ro_id"] == "RO-1013"), "the bay is not held past the new start"
    assert all(ends()[ro] <= before[ro] for ro in before)
    # A part ordered ahead for a job that never moved is not offered when it comes early (rule 7).
    post("/api/reset")
    clock(180)
    post("/api/precheck/order")
    client.headers.update(PARTS)
    try:
        r = supplier_event(client, "/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "received"})
    finally:
        client.headers.pop("X-Role", None)
    assert r.status_code == 200 and offers() == []
