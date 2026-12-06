"""Checks on reading a technician's note (spec 112). Run:  .venv/bin/python -m pytest -q"""
import email.message
import io
import json
import os
import socket
import sys
import tempfile
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, intake, llm  # noqa: E402

from supplier_events import supplier_event  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)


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


def scored(monkeypatch, tmp_path, name, right):
    """Publish a score on the 40 outside notes for a model (spec 121 rule 5), in a copy of the score file."""
    source = intake.EVAL_FILE if os.path.exists(intake.EVAL_FILE) else os.path.join(ROOT, "experiments", "out", "intake_eval.json")
    published = json.load(open(source))
    published[f"model: {name}"] = {"dev": {"right": 0, "of": 0}, "held_out": {"right": 0, "of": 0}, "outside": {"right": right, "of": 40},
                                   "wrong": [], "outside_misses": {"said_unclear": 40 - right, "read_it_wrong": 0, "opened_a_note_it_should_not": 0}}
    path = tmp_path / "intake_eval.json"
    path.write_text(json.dumps(published))
    monkeypatch.setattr(intake, "EVAL_FILE", str(path))


def test_a_wrong_model_answer_is_thrown_away_and_the_fallback_is_named(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "stand-in", 40)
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


def test_a_good_model_answer_is_used_and_labelled(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "stand-in", 40)
    note = "the explorer Pooja is on has no gasket kit"
    good = StandIn({"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "has no gasket kit"})
    monkeypatch.setattr(llm, "reader", lambda: good)
    got = read(note)
    assert got["read_by"] == "model: stand-in" and got["fell_back_because"] is None
    assert (got["kind"], got["ro_id"], got["part_id"], got["quote"]) == ("missing_part", "RO-1013", "WTR-GSK", "has no gasket kit")
    assert "RO-1013" in good.sent[0] and "WTR-GSK" in good.sent[0], "the model is given the lists it must choose from"


def test_personal_details_are_removed_before_a_note_is_sent(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "stand-in", 40)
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
        got = intake.read_with_rules(app_module.conn(), c["text"], c.get("speaker"))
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


def test_a_model_reply_reading_is_checked(monkeypatch, tmp_path):
    at_eleven(order_ahead=True)
    scored(monkeypatch, tmp_path, "stand-in", 40)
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


# Spec 121: which provider, when the model reads, and what happens when the provider says no.

class Network:
    """Takes the place of the internet for llm.py: records each request and answers as told."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.requests = reply, error, []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        body = {"choices": [{"message": {"content": json.dumps(self.reply)}}], "usage": {"prompt_tokens": 1900, "completion_tokens": 40}}
        return io.BytesIO(json.dumps(body).encode())

    def body(self, i=-1):
        return json.loads(self.requests[i].data)


def set_up(monkeypatch, provider, key="test-key", model=""):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_API_KEY", key)
    monkeypatch.setenv("LLM_MODEL", model)


def busy(retry_after="7"):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://api.groq.com/openai/v1/chat/completions", 429, "Too Many Requests", headers, None)


GOOD = {"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_clock": None, "quote": "no gasket kit"}


def test_each_provider_is_called_at_its_fixed_address(monkeypatch):
    for name in ("OPENAI_BASE_URL", "LLM_BASE_URL", "GROQ_BASE_URL", "OPENROUTER_BASE_URL", "LLM_URL"):
        monkeypatch.setenv(name, "https://somewhere-else.example/v1")
    expected = {"groq": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b"),
                "openai": ("https://api.openai.com/v1/chat/completions", "gpt-4o-mini"),
                "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "some/model")}
    for provider, (url, model) in expected.items():
        net = Network(GOOD)
        monkeypatch.setattr(llm.urllib.request, "urlopen", net)
        set_up(monkeypatch, provider, key="key-" + provider, model="some/model" if provider == "openrouter" else "")
        ask = llm.reader()
        assert ask is not None and ask.name == model, provider
        assert ask("system", "1013 no gasket kit", intake.SCHEMA) == GOOD
        request = net.requests[0]
        assert request.full_url == url and request.get_header("Authorization") == f"Bearer key-{provider}"
        assert request.get_header("User-agent") == llm.USER_AGENT, "Groq refuses Python's default user agent with a 403"
        assert net.body()["model"] == model
    set_up(monkeypatch, "groq", model="openai/gpt-oss-20b")
    assert llm.reader().name == "openai/gpt-oss-20b", "LLM_MODEL picks another model"


def test_keys_named_for_other_tools_are_never_read(monkeypatch):
    for name in ("OPENAI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.setenv(name, "a-key-for-other-work")
    for provider in ("groq", "openai", "openrouter"):
        set_up(monkeypatch, provider, key="", model="some/model")
        assert llm.reader() is None, provider
        assert "LLM_API_KEY" in llm.setup_problem()
    net = Network(GOOD)
    monkeypatch.setattr(llm.urllib.request, "urlopen", net)
    set_up(monkeypatch, "openai", key="mine")
    llm.reader()("system", "note", intake.SCHEMA)
    assert net.requests[0].get_header("Authorization") == "Bearer mine"


def test_a_setup_that_cannot_work_is_named(monkeypatch):
    set_up(monkeypatch, "", key="", model="")
    assert llm.reader() is None and llm.setup_problem() is None, "nothing set up is a choice, not a problem"
    cases = {("gorq", "k", ""): "gorq", ("", "k", ""): "LLM_PROVIDER", ("groq", "", ""): "LLM_API_KEY", ("openrouter", "k", ""): "LLM_MODEL"}
    for (provider, key, model), named in cases.items():
        set_up(monkeypatch, provider, key=key, model=model)
        assert llm.reader() is None and named in llm.setup_problem(), (provider, key, model)
        info = client.get("/api/intake/info").json()
        assert info["reader"] == "rules" and info["sends_notes_out"] is False and named in info["model_off_because"]


def test_each_provider_gets_its_own_settings(monkeypatch):
    net = Network(GOOD)
    monkeypatch.setattr(llm.urllib.request, "urlopen", net)
    for provider, model in (("groq", ""), ("openai", ""), ("openrouter", "some/model")):
        set_up(monkeypatch, provider, model=model)
        llm.reader()("system", "note", intake.SCHEMA)
        body = net.body()
        assert body["response_format"] == {"type": "json_schema", "json_schema": {"name": "reading", "strict": True, "schema": intake.SCHEMA}}
        assert [m["role"] for m in body["messages"]] == ["system", "user"]
        if provider == "groq":
            assert body["reasoning_effort"] == "low" and body["include_reasoning"] is False
        else:
            assert "reasoning_effort" not in body and "include_reasoning" not in body
        if provider == "openrouter":
            assert body["provider"] == {"data_collection": "deny"}
        else:
            assert "provider" not in body
    set_up(monkeypatch, "groq", model="qwen/qwen3.8-27b")
    llm.reader()("system", "note", intake.SCHEMA)
    assert "reasoning_effort" not in net.body(), "the gpt-oss settings are only for gpt-oss models"
    assert net.body()["reasoning_format"] == "hidden", "Qwen's thinking stays out of its JSON"


def test_a_model_reads_only_after_it_beats_the_rules(monkeypatch, tmp_path):
    at_eleven()
    note = "the explorer Pooja is on has no gasket kit"
    model = StandIn({"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "has no gasket kit"})
    monkeypatch.setattr(llm, "reader", lambda: model)
    rules = json.load(open(intake.EVAL_FILE))["rules"]["outside"]["right"]  # what the rules get today, whatever that is
    monkeypatch.setattr(intake, "EVAL_FILE", str(tmp_path / "no-such-file.json"))
    got, info = read(note), client.get("/api/intake/info").json()
    assert got["read_by"] == "rules" and model.sent == [], "an unscored model is sent no note"
    assert info["reader"] == "rules" and info["sends_notes_out"] is False and "not been scored" in info["model_off_because"]
    scored(monkeypatch, tmp_path, "stand-in", rules)  # the same as the rules: not enough
    got, info = read(note), client.get("/api/intake/info").json()
    assert got["read_by"] == "rules" and model.sent == []
    assert f"{rules} of 40" in info["model_off_because"]
    scored(monkeypatch, tmp_path, "another-model", 40)  # a score for a different model does not count
    assert read(note)["read_by"] == "rules" and model.sent == []
    scored(monkeypatch, tmp_path, "stand-in", rules + 1)
    got, info = read(note), client.get("/api/intake/info").json()
    assert got["read_by"] == "model: stand-in" and len(model.sent) == 1
    assert info["reader"] == "model: stand-in" and info["sends_notes_out"] is True and info["model_off_because"] is None


def test_a_busy_provider_falls_back_at_once_and_says_so(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "openai/gpt-oss-120b", 40)
    set_up(monkeypatch, "groq")
    net = Network(error=busy("7"))
    monkeypatch.setattr(llm.urllib.request, "urlopen", net)
    got = read("1013 no gasket kit")
    assert len(net.requests) == 1, "a person is waiting: no retry"
    assert got["read_by"] == "rules" and "busy" in got["fell_back_because"]
    assert (got["ro_id"], got["part_id"]) == ("RO-1013", "WTR-GSK")
    info = client.get("/api/intake/info").json()
    assert info["provider"] == "Groq" and info["reader"] == "model: openai/gpt-oss-120b"
    ask = llm.reader()
    assert ask("system", "note", intake.SCHEMA) is None and ask.retry_after == 7
    net.error = busy(None)
    assert ask("system", "note", intake.SCHEMA) is None and ask.retry_after == 10, "10 seconds when the provider does not say"


def test_a_slow_or_unreachable_provider_is_named(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "gpt-4o-mini", 40)
    set_up(monkeypatch, "openai")
    named = {TimeoutError("timed out"): "5 seconds",
             urllib.error.URLError(socket.timeout("timed out")): "5 seconds",
             urllib.error.URLError(OSError("no route")): "could not reach",
             urllib.error.HTTPError("https://api.openai.com/v1/chat/completions", 401, "Unauthorized", email.message.Message(), None): "401"}
    for error, words in named.items():
        monkeypatch.setattr(llm.urllib.request, "urlopen", Network(error=error))
        got = read("1013 no gasket kit")
        assert got["read_by"] == "rules" and words in got["fell_back_because"], (error, got["fell_back_because"])
        ask = llm.reader()
        ask("system", "note", intake.SCHEMA)
        assert (ask.retry_after is not None) == (words != "401"), "a scoring run tries a dropped or slow call again, never a refusal"
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(b'{"choices": [{"message": {"content": "not json"}}]}'))
    assert "not the answer asked for" in read("1013 no gasket kit")["fell_back_because"]


def test_scoring_waits_for_a_busy_provider():
    class Busy:
        name = "busy stand-in"

        def __init__(self, busy_times):
            self.busy_times, self.calls, self.retry_after = busy_times, 0, None

        def __call__(self, system, user, schema):
            self.calls += 1
            if self.calls <= self.busy_times:
                self.retry_after = 90 if self.calls == 1 else 3
                return None
            self.retry_after = None
            return GOOD

    slept = []
    ask = Busy(2)
    assert llm.ask_patiently(ask, "system", "note", intake.SCHEMA, sleep=slept.append) == (GOOD, 2)
    assert slept == [60, 3], "never more than 60 seconds at a time"
    slept.clear()
    ask = Busy(99)
    assert llm.ask_patiently(ask, "system", "note", intake.SCHEMA, sleep=slept.append) == (None, 5)
    assert ask.calls == 6 and len(slept) == 5, "6 tries in all, and no wait after the last"
    wrong = StandIn(None)  # not busy, just no answer: no waiting
    assert llm.ask_patiently(wrong, "system", "note", intake.SCHEMA, sleep=slept.append) == (None, 0) and len(wrong.sent) == 1


# Spec 124: the reader knows who is speaking.

def said(text, speaker=None):
    """Read a note as the technician's screen sends it: with the technician chosen on it."""
    body = {"text": text, "speaker": speaker} if speaker else {"text": text}
    r = client.post("/api/intake", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def where(got):
    return got["kind"], got["ro_id"], got["part_id"]


def test_a_first_person_note_means_the_speakers_job():
    at_eleven()
    assert said("no gasket kit in the bin")["kind"] == "unclear", "with nobody speaking, this names no job"
    assert where(said("no gasket kit in the bin", "Pooja")) == ("missing_part", "RO-1013", "WTR-GSK")
    assert said("the one im on has no tensioner")["kind"] == "unclear"
    assert where(said("the one im on has no tensioner", "Meera")) == ("missing_part", "RO-1007", "TMG-TNS")
    assert where(said("need an oil filter for my outback", "Meera")) == ("missing_part", "RO-1031", "OIL-FLT")
    nothing = said("my car has no battery", "Pooja")
    assert nothing["kind"] == "unclear" and "RO-1013" in nothing["why_unclear"], "it is her job, but that job has no battery"


def test_a_tie_goes_to_the_speakers_job():
    at_eleven()
    note = "the 2024 has no tensioner"  # three 2024 cars need a tensioner, two of them are in a bay
    assert said(note)["kind"] == "unclear"
    assert where(said(note, "Meera")) == ("missing_part", "RO-1007", "TMG-TNS")
    assert where(said(note, "Isha")) == ("missing_part", "RO-1021", "TMG-TNS"), "of Isha's two, the one in the bay"


def test_what_the_note_names_wins_over_the_speaker():
    at_eleven()
    assert where(said("1007 has no tensioner", "Pooja")) == ("missing_part", "RO-1007", "TMG-TNS")
    assert where(said("meera's explorer has no tensioner", "Pooja")) == ("missing_part", "RO-1007", "TMG-TNS")
    assert where(said("i checked, 1007 has no tensioner", "Pooja")) == ("missing_part", "RO-1007", "TMG-TNS"), "a number beats 'I'"


def test_no_speaker_changes_nothing_and_a_stranger_is_refused(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "stand-in", 40)
    model = StandIn({"kind": "missing_part", "ro_id": "RO-1013", "part_id": "WTR-GSK", "arrives_min": None, "quote": "no gasket kit"})
    monkeypatch.setattr(llm, "reader", lambda: model)
    said("1013 no gasket kit")
    assert set(json.loads(model.sent[0])) == {"note", "time_now", "open_repair_orders"}, "the request is as it was when the model was scored"
    assert client.post("/api/intake", json={"text": "no gasket kit", "speaker": "Nobody"}).status_code == 422


def test_a_model_cannot_read_my_car_as_someone_elses(monkeypatch, tmp_path):
    at_eleven()
    scored(monkeypatch, tmp_path, "stand-in", 40)
    note = "the explorer im on, gskt kit in the bin is for the 2.0 not the 2.5"
    wrong = StandIn({"kind": "missing_part", "ro_id": "RO-1007", "part_id": "TMG-KIT", "arrives_min": None, "quote": note})  # what a real model answered
    monkeypatch.setattr(llm, "reader", lambda: wrong)
    got = said(note, "Pooja")
    assert got["read_by"] == "rules" and where(got) == ("missing_part", "RO-1013", "WTR-GSK")
    assert "Pooja" in got["fell_back_because"]
    told = json.loads(wrong.sent[0])["written_by"]
    assert told["technician"] == "Pooja" and told["their_repair_orders"] == ["RO-1013"]
    alone = said(note)
    assert alone["read_by"] == "model: stand-in" and alone["ro_id"] == "RO-1007", "with nobody speaking, nothing can tell this is wrong"
    other = StandIn({"kind": "missing_part", "ro_id": "RO-1007", "part_id": "TMG-TNS", "arrives_min": None, "quote": "1007 has no tensioner"})
    monkeypatch.setattr(llm, "reader", lambda: other)
    got = said("i checked, 1007 has no tensioner", "Pooja")
    assert got["read_by"] == "model: stand-in" and got["ro_id"] == "RO-1007", "a number in the note lets a first-person note be about another job"


def test_a_reading_says_whose_job_it_is():
    at_eleven()
    assert said("1007 has no tensioner", "Pooja")["technician"] == "Meera"
    assert said("no gasket kit in the bin", "Pooja")["technician"] == "Pooja"
    assert said("no idea what this is about")["technician"] is None
