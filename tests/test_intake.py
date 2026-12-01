"""Checks on reading a technician's note (spec 112). Run:  .venv/bin/python -m pytest -q"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["OPENROUTER_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, intake, llm  # noqa: E402

from supplier_events import supplier_event  # noqa: E402

client = TestClient(app_module.app)


def at_eleven(order_ahead=False):
    client.post("/api/reset")
    client.post("/api/clock", json={"now_min": 180})
    if order_ahead:
        client.post("/api/precheck/order")


def read(text):
    r = client.post("/api/intake", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_shorthand_note_is_read_to_the_right_job_and_part():
    at_eleven()
    note = "1013 wp off, gskt kit in bin is for the 2.0 not 2.5t"
    got = read(note)
    assert (got["kind"], got["ro_id"], got["part_id"]) == ("missing_part", "RO-1013", "WTR-GSK")
    assert got["part_name"] == "Water pump gasket kit" and got["vehicle"] == "2020 Ford Explorer"
    assert got["quote"] == "gskt kit in bin is for the 2.0 not 2.5t", "a decimal point does not end the sentence"
    assert got["read_by"] == "rules" and got["why_unclear"] is None
    by_bay = read("bay 7 explorer - need water pump gasket set, none in stock")
    assert (by_bay["ro_id"], by_bay["part_id"]) == ("RO-1013", "WTR-GSK"), "no number: found by bay and vehicle"


def test_reading_a_note_changes_nothing():
    at_eleven()
    before, log_before = client.get("/api/day").json(), client.get("/api/log").json()
    read("1013 wp off, gskt kit in bin is for the 2.0 not 2.5t")
    after = client.get("/api/day").json()
    assert after == before and after["open_proposal_id"] is None and client.get("/api/log").json() == log_before


def test_a_note_that_cannot_be_read_says_why():
    at_eleven()
    for note, word in (("9999 needs a water pump", "repair order"), ("1013 thermostat housing bolt snapped, need 1", "part"),
                       ("1026 done, corolla ready for pickup", ""), ("explorer needs a part", "")):
        got = read(note)
        assert got["kind"] == "unclear" and got["why_unclear"], note
        assert word in got["why_unclear"]
    assert client.post("/api/intake", json={"text": ""}).status_code == 422
    assert client.post("/api/intake", json={"text": "x" * 601}).status_code == 422


def test_a_note_about_a_late_part_is_read_with_its_new_time():
    at_eleven(order_ahead=True)
    got = read("north says tensioner for 1017 wont be here till 12:30")
    assert (got["kind"], got["ro_id"], got["part_id"], got["arrives_min"]) == ("late_part", "RO-1017", "TMG-TNS", 270)
    at_eleven()  # nothing was ordered, so nothing can be late
    assert read("north says tensioner for 1017 wont be here till 12:30")["kind"] != "late_part"


class StandIn:
    """Takes the place of a real model in tests. Returns whatever it was told to."""
    name = "stand-in"

    def __init__(self, answer):
        self.answer, self.sent = answer, []

    def __call__(self, system, user, schema):
        self.sent.append(user)
        return self.answer


def test_a_wrong_model_answer_is_thrown_away_and_the_fallback_is_named(monkeypatch):
    at_eleven()
    note = "1013 wp off, gskt kit in bin is for the 2.0 not 2.5t"
    wrong = [
        {"kind": "missing_part", "ro_id": "RO-4242", "part_id": "WTR-GSK", "arrives_min": None, "quote": "gskt kit"},  # no such order
        {"kind": "missing_part", "ro_id": "RO-1013", "part_id": "BAT-H6", "arrives_min": None, "quote": "gskt kit"},   # not a part of this job
        {"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "the kit is missing"},  # words not in the note
        None,                                                                                                              # no answer at all
    ]
    for answer in wrong:
        monkeypatch.setattr(llm, "reader", lambda a=answer: StandIn(a))
        got = read(note)
        assert got["read_by"] == "rules" and got["fell_back_because"], answer
        assert (got["ro_id"], got["part_id"]) == ("RO-1013", "WTR-GSK")


def test_a_good_model_answer_is_used_and_labelled(monkeypatch):
    at_eleven()
    note = "the explorer Pooja is on has no gasket kit"
    good = StandIn({"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "has no gasket kit"})
    monkeypatch.setattr(llm, "reader", lambda: good)
    got = read(note)
    assert got["read_by"] == "model: stand-in" and got["fell_back_because"] is None
    assert (got["kind"], got["ro_id"], got["part_id"], got["quote"]) == ("missing_part", "RO-1013", "WTR-GSK", "has no gasket kit")
    assert "RO-1013" in good.sent[0] and "WTR-GSK" in good.sent[0], "the model is given the lists it must choose from"


def test_personal_details_are_removed_before_a_note_is_sent(monkeypatch):
    at_eleven()
    seen = StandIn(None)
    monkeypatch.setattr(llm, "reader", lambda: seen)
    read("1013 no gasket kit. customer Rick 555-201-8890 rick@example.com vin 1FM5K8D86LGA12345 wants a call")
    sent = seen.sent[0]
    assert "555-201-8890" not in sent and "rick@example.com" not in sent and "1FM5K8D86LGA12345" not in sent
    assert "gasket kit" in sent


def test_the_published_score_matches_the_rules_reader():
    cases = [json.loads(l) for l in open(os.path.join(ROOT, "tests", "intake_cases.jsonl"))]
    assert len(cases) >= 70 and {c["split"] for c in cases} == {"dev", "held_out", "outside"}
    published = json.load(open(os.path.join(ROOT, "experiments", "out", "intake_eval.json")))["rules"]
    at_eleven(order_ahead=True)
    right = {"dev": 0, "held_out": 0, "outside": 0}
    for c in cases:
        got = intake.read_with_rules(app_module.conn(), c["text"])
        right[c["split"]] += intake.same_reading(got, c)
    assert all(published[s]["right"] == right[s] for s in right)
    assert sum(c["split"] == "outside" for c in cases) == 40, "the outside notes are frozen: none added, none removed"
    assert all(published[s]["of"] == sum(c["split"] == s for c in cases) for s in right)
    assert right["outside"] < published["outside"]["of"], "if this ever reads every outside note, suspect that someone tuned on them"
    info = client.get("/api/intake/info").json()
    assert info["reader"] == "rules" and info["sends_notes_out"] is False and info["eval"]["rules"]["outside"]["right"] == right["outside"]


# Spec 114: a source's reply about a part already ordered.

def test_a_reply_is_read_to_the_right_request():
    at_eleven(order_ahead=True)  # RO-1017 tensioner from North due 11:40; RO-1035 and RO-1040 pads from East due 12:20
    got = read("north confirmed the tensioner")
    assert (got["kind"], got["ro_id"], got["part_id"]) == ("confirmed", "RO-1017", "TMG-TNS"), "no repair order named: found by part and source"
    assert got["source_name"] == "Sister store North" and got["quote"].lower() in "north confirmed the tensioner"
    here = read("1035 pads from east arrived")
    assert (here["kind"], here["ro_id"], here["part_id"], here["source_name"]) == ("received", "RO-1035", "BRK-PAD-F", "Sister store East")
    no = read("east called, cant get the brake pads for 1040, sold out")
    assert (no["kind"], no["ro_id"], no["part_id"]) == ("cannot_supply", "RO-1040", "BRK-PAD-F")
    assert read("1013 wp off, gskt kit in bin is for the 2.0 not 2.5t")["source_name"] is None, "a technician's note is not a reply"


def test_a_confirm_with_a_later_time_is_late():
    at_eleven(order_ahead=True)
    later = read("north says tensioner for 1017 confirmed for 12:10")
    assert (later["kind"], later["ro_id"], later["arrives_min"]) == ("late_part", "RO-1017", 250)
    same = read("east confirmed 1035 pads for 12:20")
    assert (same["kind"], same["ro_id"], same["arrives_min"]) == ("confirmed", "RO-1035", None), "the recorded time is not a delay"
    till = read("east cant get the pads for 1040 till 14:00")
    assert (till["kind"], till["ro_id"], till["arrives_min"]) == ("late_part", "RO-1040", 360), "a later time wins over cannot supply"


def test_a_reply_that_cannot_be_read_says_why():
    at_eleven(order_ahead=True)
    denial = read("north hasnt confirmed the tensioner yet")
    assert denial["kind"] == "unclear" and denial["why_unclear"]
    two = read("east confirmed the pads")
    assert two["kind"] == "unclear" and "repair order number" in two["why_unclear"]
    wrong = read("vendor confirmed the tensioner for 1017")
    assert wrong["kind"] == "unclear" and "Sister store North" in wrong["why_unclear"]
    supplier_event(client, "/api/requests/answer", {"ro_id": "RO-1035", "part_id": "BRK-PAD-F", "answer": "confirmed"})
    again = read("east confirmed 1035 pads")
    assert again["kind"] == "unclear" and "already confirmed" in again["why_unclear"]
    supplier_event(client, "/api/requests/answer", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "answer": "received"})
    for note in ("tensioner for 1017 is here", "north says tensioner for 1017 wont be here till 12:30"):
        got = read(note)
        assert got["kind"] == "unclear" and "already" in got["why_unclear"], note
    supplier_event(client, "/api/requests/answer", {"ro_id": "RO-1035", "part_id": "BRK-PAD-F", "answer": "received"})
    other = read("pads from east arrived")
    assert (other["kind"], other["ro_id"]) == ("received", "RO-1040"), "the pads already here for RO-1035 do not count"
    client.post("/api/clock", json={"now_min": 345})
    overdue = read("east cant get the brake pads for 1040")
    assert overdue["kind"] == "cannot_supply" and overdue["request"]["request_id"]


def test_reading_a_reply_changes_nothing():
    at_eleven(order_ahead=True)
    before, log_before = client.get("/api/day").json(), client.get("/api/log").json()
    for note in ("north confirmed the tensioner", "1035 pads from east arrived", "east cant get the brake pads for 1040"):
        assert read(note)["kind"] != "unclear", note
    assert client.get("/api/day").json() == before and client.get("/api/log").json() == log_before


def test_a_model_reply_reading_is_checked(monkeypatch):
    at_eleven(order_ahead=True)
    note = "north confirmed the tensioner"
    good = StandIn({"kind": "confirmed", "ro_id": "RO-1017", "part_id": "TMG-TNS", "arrives_min": None, "quote": "north confirmed the tensioner"})
    monkeypatch.setattr(llm, "reader", lambda: good)
    got = read(note)
    assert (got["kind"], got["ro_id"], got["read_by"]) == ("confirmed", "RO-1017", "model: stand-in")
    assert "Sister store North" in good.sent[0], "the model is told where each part was ordered from"
    bad = StandIn({"kind": "confirmed", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "north confirmed"})
    monkeypatch.setattr(llm, "reader", lambda: bad)
    got = read(note)
    assert got["read_by"] == "rules" and "on its way" in got["fell_back_because"]
    assert (got["kind"], got["ro_id"]) == ("confirmed", "RO-1017")


# Spec 120: notes that were spoken.

def test_a_spoken_job_number_is_read():
    at_eleven()
    for note in ("ten thirteen no gasket kit", "one zero one three no gasket kit", "10 13 gasket kit missing",
                 "one thousand thirteen, the gasket kit is missing", "ten oh seven tensioner not in the cage",
                 "the explorer in bay seven has no gasket kit"):
        got = read(note)
        expected = ("RO-1007", "TMG-TNS") if "tensioner" in note else ("RO-1013", "WTR-GSK")
        assert (got["kind"], got["ro_id"], got["part_id"]) == ("missing_part", *expected), note
        assert got["quote"].lower() in note, "the quote is still the note's own words"
    assert read("ten ninety nine needs a water pump")["kind"] == "unclear", "only a number that is an open repair order counts"


def test_a_time_is_not_taken_for_a_job_number():
    at_eleven(order_ahead=True)
    assert read("10:13 no gasket kit")["ro_id"] == "RO-1013", "nothing else names an order, and nothing marks it as a time"
    late = read("north says tensioner for 1017 wont be here till 12:30")
    assert (late["kind"], late["ro_id"], late["arrives_min"]) == ("late_part", "RO-1017", 270)
    for note in ("customer is coming at ten thirty for the car", "the pads wont be here till 10:35", "need the rotors by 10:30"):
        assert read(note)["ro_id"] not in ("RO-1030", "RO-1035"), note


def test_common_mishearings_of_parts_are_read():
    at_eleven()
    for note, ro, part in (("1013 no gas kit in the bin", "RO-1013", "WTR-GSK"), ("ten twenty three break pads are the wrong ones", "RO-1023", "BRK-PAD-F"),
                           ("1035 routers are scored need new ones", "RO-1035", "BRK-ROT-F"), ("1035 break fluid is low need a bottle", "RO-1035", "BRK-FLD")):
        got = read(note)
        assert (got["kind"], got["ro_id"], got["part_id"]) == ("missing_part", ro, part), note
    assert read("1013 routers are scored")["kind"] == "unclear", "only for a job that needs that part"
