"""The customer's own page (spec 156)."""
import pytest

from test_parts_day import MANAGER, PARTS, client, fresh, get, post, tech


@pytest.fixture(autouse=True, scope="module")
def leave_a_fresh_day():
    """The test files share one day: leave it as a reset leaves it, for whichever file runs next."""
    yield
    post("/api/reset")

GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}


def link(ro):
    return post(f"/api/customers/{ro}/link", MANAGER)["token"]


def late_message():
    """A plan makes a car late, and the service manager sends its customer the message. Returns (repair order, token)."""
    fresh()
    p = post("/api/stalls", MANAGER, GASKET)
    option = next(o for o in p["options"] if o["missed_promises"])
    post(f"/api/proposals/{p['id']}/approve", MANAGER, {"option": option["key"], "plan_version": p["plan_version"], "ro_id": "RO-1013"})
    tell = next(i for i in get("/api/roles")["todo"]["manager"] if i["kind"] == "tell_customer")
    token = link(tell["ro_id"])
    assert not get(f"/api/c/{token}", {})["can_answer_delay"], "nothing sent yet"
    post(f"/api/notices/{tell['notice_id']}/done", MANAGER)
    return tell["ro_id"], token


def test_only_the_manager_gives_out_a_link_and_it_stays_the_same():
    fresh()
    token = link("RO-1013")
    assert link("RO-1013") == token and link("RO-1007") != token
    post("/api/customers/RO-1013/link", PARTS, status=403)
    post("/api/customers/RO-1013/link", tech("Pooja"), status=403)
    post("/api/customers/RO-9999/link", MANAGER, status=404)


def test_the_page_shows_one_car_and_nothing_else():
    fresh()
    page = get(f"/api/c/{link('RO-1013')}", {})
    assert page["ro_id"] == "RO-1013" and page["stage"] in ("checked_in", "waiting_for_part")
    assert page["customer"] and " " not in page["customer"], "first name only"
    assert set(page) == {"shop", "customer", "vehicle", "ro_id", "job", "stage", "now_min", "promise_min", "ready_min", "tomorrow",
                         "messages", "can_answer_delay", "replies", "asks"}
    get("/api/c/notarealtoken0", {}, status=404)
    get("/api/c/bad!", {}, status=422)


def test_a_sent_message_appears_and_can_be_answered_once():
    ro, token = late_message()
    page = get(f"/api/c/{token}", {})
    assert page["messages"] and page["can_answer_delay"]
    after = post(f"/api/c/{token}/reply", {}, {"answer": "call"})
    assert not after["can_answer_delay"] and after["replies"][-1]["answer"] == "call"
    post(f"/api/c/{token}/reply", {}, {"answer": "fine"}, status=409)
    todo = get("/api/roles")["todo"]["manager"]
    assert any(i["kind"] == "customer_reply" and i["ro_id"] == ro and "call" in i["text"] for i in todo)
    assert any("would like a call" in i["text"] for i in get("/api/feed?role=manager")["items"])


def test_collecting_tomorrow_frees_today():
    ro, token = late_message()
    before = get("/api/day")["plan_version"]
    page = post(f"/api/c/{token}/reply", {}, {"answer": "tomorrow"})
    assert page["tomorrow"]
    car = next(c for c in get("/api/customers")["customers"] if c["ro_id"] == ro)
    assert car["late_min"] == 0
    assert get("/api/day")["plan_version"] > before


def test_extra_work_goes_to_the_customer_and_the_answer_comes_back():
    fresh()
    day = get("/api/day")
    job = next(o for o in day["orders"] if o["status"] == "in_progress" and not o["short_of_parts"])
    who = tech(job["technician"])
    post(f"/api/jobs/{job['id']}/start", who)
    flag = post("/api/notes/flag", who, {"ro_id": job["id"], "what": "more_work", "text": "rear brake pads are worn out"})["notice_id"]
    post(f"/api/notices/{flag}/ask-customer", PARTS, status=403)
    post(f"/api/notices/{flag}/ask-customer", MANAGER)
    token = link(job["id"])
    asks = get(f"/api/c/{token}", {})["asks"]
    assert len(asks) == 1 and "rear brake pads are worn out" in asks[0]["text"] and asks[0]["answer"] is None
    other = link(next(o["id"] for o in day["orders"] if o["id"] != job["id"]))
    post(f"/api/c/{other}/asks/{asks[0]['id']}", {}, {"yes": True}, status=409)
    page = post(f"/api/c/{token}/asks/{asks[0]['id']}", {}, {"yes": True})
    assert page["asks"][0]["answer"] == "yes"
    post(f"/api/c/{token}/asks/{asks[0]['id']}", {}, {"yes": False}, status=409)
    mine = get("/api/roles", who)["todo"]["technician"]
    assert any(i["kind"] == "customer_answer" and i["ro_id"] == job["id"] for i in mine)
    assert any(i["kind"] == "customer_reply" and "said yes" in i["text"] for i in get("/api/roles")["todo"]["manager"])


def test_only_extra_work_or_a_question_can_be_passed_on():
    fresh()
    day = get("/api/day")
    job = next(o for o in day["orders"] if o["status"] == "in_progress" and not o["short_of_parts"])
    who = tech(job["technician"])
    flag = post("/api/notes/flag", who, {"ro_id": job["id"], "what": "help"})["notice_id"]
    r = client.post(f"/api/notices/{flag}/ask-customer", headers=MANAGER)
    assert r.status_code == 409


def test_the_link_alone_opens_its_own_day():
    mine = {"X-Role": "manager", "X-Demo-Day": "e5" * 16}
    client.post("/api/reset", headers=mine)
    token = client.post("/api/customers/RO-1013/link", headers=mine).json()["token"]
    page = client.get(f"/api/c/{token}")
    assert page.status_code == 200 and page.json()["ro_id"] == "RO-1013", "no day or shop in the request: the token says which"
