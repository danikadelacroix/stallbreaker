"""Checks on what the bell tells each person (spec 134). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402
from supplier_events import supplier_event  # noqa: E402

from backend import app as app_module  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)
GASKET = {"ro_id": "RO-1013", "part_id": "WTR-GSK"}
VENDOR = {**GASKET, "force_source": "vendor"}  # these tests walk the local vendor plan, which moves two jobs (spec 151 made North the pick)


def post(path, body=None):
    if path.startswith(("/api/late/", "/api/requests/")):  # a reply about an ordered part names which order
        r = supplier_event(client, path, body)
    else:
        r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def get(path, **params):
    r = client.get(path, params=params or None)
    assert r.status_code == 200, r.text
    return r.json()


def approve(proposal, option=0):
    chosen = proposal["options"][option]
    post(f"/api/proposals/{proposal['id']}/approve", {"option": chosen["key"], "plan_version": proposal["plan_version"], "ro_id": proposal["ro_id"]})
    return chosen


def unchanged_by(ask):
    before = (get("/api/day"), get("/api/log"), get("/api/precheck"), get("/api/roles"))
    ask()
    ask()
    return (get("/api/day"), get("/api/log"), get("/api/precheck"), get("/api/roles")) == before

PAGES = {"today", "schedule", "activity", "jobs", "parts"}
MANAGER, PARTS, POOJA, DIYA, MEERA = ("manager",), ("parts",), ("technician", "Pooja"), ("technician", "Diya"), ("technician", "Meera")


def feed(role, technician=None):
    """Each person asks for their own list (spec 138)."""
    r = client.get("/api/feed", params={"role": role, **({"technician": technician} if technician else {})},
                   headers={"X-Role": role, **({"X-Person": technician} if technician else {})})
    assert r.status_code == 200, r.text
    return r.json()


def items(who):
    return feed(*who)["items"]


def kinds(who):
    return [i["kind"] for i in items(who)]


def test_the_morning_has_one_line_each():
    post("/api/reset")
    for who in (MANAGER, PARTS, POOJA):
        assert [(i["kind"], i["at_min"]) for i in items(who)] == [("morning_plan", 0)]
    assert "40 repair orders" in items(MANAGER)[0]["text"]
    assert "2 jobs" in items(POOJA)[0]["text"] and items(POOJA)[0]["page"] == "jobs"


def test_a_report_reaches_the_manager_and_the_counter():
    post("/api/reset")
    post("/api/shortages", GASKET)
    top = items(MANAGER)[0]
    assert (top["kind"], top["ro_id"], top["page"], top["at_min"]) == ("shortage_reported", "RO-1013", "schedule", 150)
    assert "Pooja" in top["text"] and "water pump gasket kit" in top["text"]
    assert kinds(PARTS) == ["shortage_reported", "morning_plan"]
    assert kinds(POOJA) == ["morning_plan"] and kinds(MEERA) == ["morning_plan"]  # her own action, and not Meera's business
    entry = get("/api/log")[0]
    assert (entry["kind"], entry["at_min"], entry["detail"]) == ("shortage_reported", 150, {"ro_id": "RO-1013", "part": "Water pump gasket kit", "technician": "Pooja", "by": "Leela Nair"})  # whose job, and who said so (spec 138)
    post("/api/shortages", GASKET)  # said twice, written once
    assert [e["kind"] for e in get("/api/log")].count("shortage_reported") == 1


def test_an_approved_plan_reaches_the_people_it_changes():
    post("/api/reset")
    post("/api/shortages", GASKET)
    approve(post("/api/stalls", VENDOR))
    order = items(PARTS)[0]
    assert (order["kind"], order["ro_id"], order["page"]) == ("order_placed", "RO-1013", "parts")
    assert "Local vendor" in order["text"] and "11:30" in order["text"] and "water pump gasket kit" in order["text"]
    pooja, diya = items(POOJA)[0], items(DIYA)[0]
    assert (pooja["kind"], pooja["ro_id"], pooja["page"]) == ("plan_changed", "RO-1013", "jobs") and "Bay 4 at 11:30" in pooja["text"]
    assert (diya["kind"], diya["ro_id"]) == ("plan_changed", "RO-1024")
    assert kinds(MEERA) == ["morning_plan"]
    assert items(MANAGER)[0]["kind"] == "plan_approved" and items(MANAGER)[0]["page"] == "activity"


def test_a_part_arriving_is_told():
    post("/api/reset")
    approve(post("/api/stalls", VENDOR))
    post("/api/requests/answer", {**GASKET, "answer": "confirmed"})
    assert items(MANAGER)[0]["kind"] == "part_confirmed" and kinds(POOJA)[0] == "plan_changed"
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    for who in (MANAGER, POOJA):
        top = items(who)[0]
        assert (top["kind"], top["ro_id"]) == ("part_received", "RO-1013") and "is here" in top["text"]
    assert kinds(DIYA)[0] == "plan_changed"  # it is not her part


def test_newest_first_with_a_page():
    post("/api/reset")
    post("/api/shortages", GASKET)
    approve(post("/api/stalls", VENDOR))
    post("/api/precheck/order")
    post("/api/requests/answer", {**GASKET, "answer": "received"})
    assert kinds(MANAGER) == ["part_received", "parts_ordered_ahead", "plan_approved", "shortage_reported", "morning_plan"]
    # the service manager took the part in, so the parts counter is told (spec 141 rule 9)
    assert kinds(PARTS) == ["part_received", "parts_ordered_ahead", "order_placed", "shortage_reported", "morning_plan"]
    assert kinds(POOJA) == ["part_received", "plan_changed", "morning_plan"]
    for who in (MANAGER, PARTS, POOJA, DIYA, MEERA):
        got = items(who)
        assert [i["at_min"] for i in got] == sorted((i["at_min"] for i in got), reverse=True)
        assert len({i["id"] for i in got}) == len(got)
        assert all(i["page"] in PAGES and i["text"] for i in got)


def test_a_reset_starts_the_list_again():
    post("/api/reset")
    first = feed("manager")["epoch"]
    post("/api/shortages", GASKET)
    assert feed("manager")["epoch"] == first  # what happens during the day does not change it
    post("/api/reset")
    again = feed("manager")
    assert again["epoch"] != first and [i["kind"] for i in again["items"]] == ["morning_plan"]
    assert feed("parts")["epoch"] == again["epoch"]


def test_an_unknown_role_is_refused():
    assert client.get("/api/feed", params={"role": "owner"}).status_code == 422
    nobody = {"X-Role": "technician", "X-Person": "Nobody"}  # not on the day: not let in at all (spec 138 rule 1)
    assert client.get("/api/feed", params={"role": "technician", "technician": "Nobody"}, headers=nobody).status_code == 401


def test_the_feed_changes_nothing():
    post("/api/reset")
    post("/api/shortages", GASKET)
    assert unchanged_by(lambda: [feed("manager"), feed("parts"), feed("technician", "Pooja")])
