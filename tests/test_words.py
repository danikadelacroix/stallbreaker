"""Checks on the reason for a plan and the customer messages (spec 103). Run:  .venv/bin/python -m pytest -q"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402
from supplier_events import supplier_event  # noqa: E402

from backend import app as app_module, llm  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)

# On the fresh day the recommended plan for RO-1013 is the local vendor at 11:30 for $85: 1 promise missed by
# 30 minutes, 2 jobs moved; if nobody re-plans, the OEM depot at 14:30, 2 promises missed, 375 late minutes.
# RO-1013 was promised 14:00 and would be ready 14:30.
REASON = ("The local vendor is the fastest safe source and gets the gasket kit here at 11:30. "
          "Re-planning misses 1 promise by 30 minutes; waiting for the OEM depot would miss 2.")
MESSAGE = ("Update on your 2020 Ford Explorer (RO-1013): a part for the repair had to be brought in, "
           "so it will be ready at 14:30, not 14:00 as promised. We are sorry for the delay.")
GOOD = {"reason": REASON, "messages": [{"ro_id": "RO-1013", "text": MESSAGE}]}


class StandIn:
    """Takes the place of a real model. Returns whatever it was told to, and keeps what it was sent."""
    name = "stand-in"

    def __init__(self, answer, problem=None):
        self.answer, self.problem, self.sent, self.system, self.schema = answer, problem, [], None, None

    def __call__(self, system, user, schema):
        self.sent.append(user)
        self.system, self.schema = system, schema
        return self.answer


def post(path, body=None, status=200):
    if path.startswith(("/api/late/", "/api/requests/")):  # a reply about an ordered part names which order (Anjali's request ids)
        r = supplier_event(client, path, body)
    else:
        r = client.post(path, json=body)
    assert r.status_code == status, r.text
    return r.json()


def stalled():
    post("/api/reset")
    return post("/api/stalls", VENDOR)


def words(proposal, option=0, status=200):
    return post(f"/api/proposals/{proposal['id']}/words", {"option": proposal["options"][option]["key"]}, status)


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})


def with_model(monkeypatch, answer, problem=None):
    model = StandIn(answer, problem)
    monkeypatch.setattr(llm, "reader", lambda: model)
    return model


def test_without_a_model_the_words_are_fixed_wording():
    proposal = stalled()
    w = words(proposal)
    assert w["option"] == proposal["options"][0]["key"]
    assert w["reason_by"] == "fixed wording" and w["fell_back_because"] is None
    assert "Local vendor" in w["reason"] and "11:30" in w["reason"] and len(w["reason"]) <= 320
    assert [(m["ro_id"], m["written_by"]) for m in w["messages"]] == [("RO-1013", "fixed wording")]
    text = w["messages"][0]["text"]
    assert "RO-1013" in text and "14:30" in text and "$" not in text and len(text) <= 400
    assert w["messages"][0]["vehicle"] == "2020 Ford Explorer"
    words(proposal, status=200)
    post(f"/api/proposals/{proposal['id']}/words", {"option": "no-such-plan"}, status=422)
    post(f"/api/proposals/{proposal['id']}/dismiss")
    words(proposal, status=409)


def test_a_models_messages_are_used_and_the_reason_stays_fixed(monkeypatch):
    with_model(monkeypatch, GOOD)  # the stand-in offers a reason too; a real model is not even asked for one
    w = words(stalled())
    assert [(m["ro_id"], m["text"], m["written_by"]) for m in w["messages"]] == [("RO-1013", MESSAGE, "model: stand-in")]
    assert w["reason_by"] == "fixed wording" and w["reason"] != REASON, "the reason is built from the plan, never written by a model"
    assert "Local vendor" in w["reason"] and "11:30" in w["reason"]
    assert w["fell_back_because"] is None


def test_an_invented_time_or_number_is_thrown_away(monkeypatch):
    wrong = {"13:15": MESSAGE.replace("14:00", "13:15"),
             "45": MESSAGE + " That is 45 minutes of extra waiting.",
             "400 characters": MESSAGE + " We really are very sorry about this." * 9}
    for named, text in wrong.items():
        with_model(monkeypatch, {"messages": [{"ro_id": "RO-1013", "text": text}]})
        w = words(stalled())
        assert w["messages"][0]["written_by"] == "fixed wording" and w["messages"][0]["text"] != text, named
        assert named in w["fell_back_because"], w["fell_back_because"]


def test_a_customer_message_keeps_to_its_own_repair(monkeypatch):
    broken = {
        "money": MESSAGE + " The part cost $85.",
        "another repair order": MESSAGE + " RO-1024 moved to make room.",
        "the source": MESSAGE.replace("had to be brought in", "is coming from Local vendor"),
        "no new ready time": "Update on your 2020 Ford Explorer (RO-1013): it will be a little late. We are sorry for the delay.",
        "not its repair order": MESSAGE.replace("(RO-1013)", ""),
    }
    for what, text in broken.items():
        with_model(monkeypatch, {"reason": REASON, "messages": [{"ro_id": "RO-1013", "text": text}]})
        w = words(stalled())
        assert w["messages"][0]["written_by"] == "fixed wording" and w["messages"][0]["text"] != text, what
        assert w["fell_back_because"] and w["reason_by"] == "fixed wording", what
    with_model(monkeypatch, {"reason": REASON, "messages": []})
    w = words(stalled())
    assert [(m["ro_id"], m["written_by"]) for m in w["messages"]] == [("RO-1013", "fixed wording")], "a customer due a message always gets one"
    with_model(monkeypatch, {"reason": REASON, "messages": GOOD["messages"] + [{"ro_id": "RO-1024", "text": "Your car moved bays."}]})
    w = words(stalled())
    assert [m["ro_id"] for m in w["messages"]] == ["RO-1013"], "no message for a customer who is not late"
    assert "RO-1024" in w["fell_back_because"]


def test_the_model_is_given_only_the_plans_facts(monkeypatch):
    model = with_model(monkeypatch, GOOD)
    words(stalled())
    sent = model.sent[0]
    facts = json.loads(sent)
    for needed in ("RO-1013", "2020 Ford Explorer", "Water pump gasket kit", "Local vendor", "OEM depot", "11:30", "14:00", "14:30", "RO-1024"):
        assert needed in sent, needed
    assert "why_not" in sent or "late minutes" in sent, "why each other source lost is part of the facts"
    assert "assignments" not in sent and "RO-1001" not in sent, "the rest of the day is not sent"
    assert not any(k in sent.lower() for k in ("phone", "email", "customer_name")), "nothing about a person"
    assert {m["ro_id"] for m in facts["customers_to_tell"]} == {"RO-1013"}
    assert set(model.schema["required"]) == {"messages"} and model.schema["additionalProperties"] is False, "the model is asked for messages only"
    assert "never" in model.system.lower()


def test_a_busy_provider_gives_fixed_wording(monkeypatch):
    with_model(monkeypatch, None, problem="Groq is busy (too many requests right now)")
    w = words(stalled())
    assert w["reason_by"] == "fixed wording" and w["messages"][0]["written_by"] == "fixed wording"
    assert "busy" in w["fell_back_because"]


def test_a_plans_words_are_written_once(monkeypatch):
    model = with_model(monkeypatch, GOOD)
    proposal = stalled()
    first, second = words(proposal), words(proposal)
    assert first == second and len(model.sent) == 1
    words(proposal, option=1)
    assert len(model.sent) == 2, "another plan gets its own words"
    assert client.get(f"/api/proposals/{proposal['id']}").json()["status"] == "open"


def test_the_log_keeps_the_words_and_the_plan_is_unchanged(monkeypatch):
    def plan():
        return [(o["id"], o["start_min"], o["end_min"], o["technician"], o["bay"]) for o in client.get("/api/day").json()["orders"]]
    proposal = stalled()
    approve(proposal)  # no model, and the card was never opened
    plain, entry = plan(), client.get("/api/log").json()[0]["detail"]
    assert entry["reason_by"] == "fixed wording" and entry["reason"]
    assert [(m["ro_id"], m["written_by"]) for m in entry["customer_messages"]] == [("RO-1013", "fixed wording")]

    with_model(monkeypatch, GOOD)
    proposal = stalled()
    words(proposal)
    approve(proposal)
    entry = client.get("/api/log").json()[0]["detail"]
    assert entry["reason_by"] == "fixed wording" and entry["reason"] and entry["reason"] != REASON
    assert [(m["ro_id"], m["text"], m["written_by"]) for m in entry["customer_messages"]] == [("RO-1013", MESSAGE, "model: stand-in")]
    assert plan() == plain, "the plan is the same with and without a model"



def test_a_plan_with_nobody_to_tell_asks_the_model_nothing(monkeypatch):
    model = with_model(monkeypatch, GOOD)
    post("/api/reset")
    post("/api/precheck/order")
    refused = post("/api/late/replan", {"ro_id": "RO-1017", "part_id": "TMG-TNS", "cannot_supply": True})
    assert refused["options"][0]["missed_promises"] == 0, "on the demo day this plan makes no customer late"
    w = words(refused)
    assert w["messages"] == [] and w["reason"] and w["reason_by"] == "fixed wording"
    assert model.sent == [] and w["fell_back_because"] is None
