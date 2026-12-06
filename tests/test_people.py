"""Checks that the people of the shop have names (spec 129). Run:  .venv/bin/python -m pytest -q"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = os.environ["LLM_MODEL"] = ""  # tests never call a real model, whatever is in .env

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module, db, llm, repo, seed  # noqa: E402

client = TestClient(app_module.app, headers={"X-Role": "manager"})  # the service manager, unless a request says who else (spec 138)


def fresh():
    r = client.post("/api/reset")
    assert r.status_code == 200, r.text
    return r.json()["day"]


def full(name):
    """A first name and a last name."""
    return len(name.split()) >= 2


def test_the_staff_have_names():
    day = fresh()
    staff = {s["role"]: s for s in day["staff"]}
    assert set(staff) == {"manager", "parts"}, "one service manager and one parts counter lead"
    assert all(s["id"] and full(s["name"]) for s in staff.values())
    for t in day["technicians"]:
        assert full(t["name"]) and t["name"].split()[0] == t["id"], "a full name, and the first name is still the id"
    assert {o["technician"] for o in day["orders"]} <= {t["id"] for t in day["technicians"]}, "jobs still name technicians by id"


def test_every_repair_order_has_a_customer():
    day = fresh()
    names = {o["id"]: o["customer"] for o in day["orders"]}
    assert len(names) == 40 and all(full(n) for n in names.values())
    assert len(set(names.values())) == 40, "no two orders of the demo day share a customer"
    assert {o["id"]: o["customer"] for o in fresh()["orders"]} == names, "a reset gives the same names"


def test_a_customers_name_is_not_sent_to_the_model(monkeypatch):
    day = fresh()
    sent = []

    class StandIn:
        name = "stand-in"

        def __call__(self, system, user, schema):
            sent.append(system + user)
            return {"messages": []}

    monkeypatch.setattr(llm, "reader", lambda: StandIn())
    proposal = client.post("/api/stalls", json={"ro_id": "RO-1013", "part_id": "WTR-GSK"}).json()
    r = client.post(f"/api/proposals/{proposal['id']}/words", json={"option": proposal["options"][0]["key"]})
    assert r.status_code == 200 and sent, "the model was asked for the customer message"
    for o in day["orders"]:
        assert o["customer"] not in sent[0], f"{o['id']}'s customer is named in what the model was sent"
    assert o["customer"] not in r.json()["messages"][0]["text"], "the message is addressed by the vehicle and the order"


def test_an_older_day_gets_its_names():
    path = os.path.join(tempfile.mkdtemp(), "older.db")
    conn = db.connect(path)
    seed.build(conn)
    named = repo.day(conn)
    plan = [tuple(r) for r in conn.execute("SELECT * FROM assignments ORDER BY ro_id")]
    version = db.get_meta(conn, "plan_version")
    # Put the day back to how days were saved before this spec: no staff, first names only, no customers.
    conn.executescript("""
        DROP TABLE staff;
        UPDATE technicians SET name = id;
        CREATE TABLE older AS SELECT id, vehicle, job_code, description, minutes, skill, bay_kinds, release_min, promise_min,
          roll_out_min, set_up_min FROM repair_orders;
        DROP TABLE repair_orders;
        ALTER TABLE older RENAME TO repair_orders;
    """)
    conn.commit()
    conn.close()

    conn = db.connect(path)
    day = repo.day(conn)
    assert day["staff"] == named["staff"]
    assert [t["name"] for t in day["technicians"]] == [t["name"] for t in named["technicians"]]
    assert [o["customer"] for o in day["orders"]] == [o["customer"] for o in named["orders"]]
    assert [tuple(r) for r in conn.execute("SELECT * FROM assignments ORDER BY ro_id")] == plan, "the plan is untouched"
    assert db.get_meta(conn, "plan_version") == version, "and so is its version"
