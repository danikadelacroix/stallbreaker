"""Checks for a note or a photo for the service manager (spec 140). Run:  .venv/bin/python -m pytest -q"""
import base64
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("STALLBREAKER_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as app_module  # noqa: E402
from backend import llm  # noqa: E402

client = TestClient(app_module.app)  # each request says who is asking (spec 138)
MANAGER, PARTS = {"X-Role": "manager"}, {"X-Role": "parts"}
JPEG = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 8 + b"\xff\xd9"  # small, and starts the way every JPEG does
LIMIT = 300 * 1024


def tech(name):
    return {"X-Role": "technician", "X-Person": name}


POOJA = tech("Pooja")


def get(path, who=MANAGER, status=200):
    r = client.get(path, headers=who)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def post(path, who=MANAGER, body=None, status=200):
    r = client.post(path, headers=who, json=body)
    assert r.status_code == status, f"{path} as {who}: {r.status_code} {r.text}"
    return r.json()


def fresh():
    post("/api/reset")
    return get("/api/day")


def order(ro_id, who=MANAGER):
    return next(o for o in get("/api/day", who)["orders"] if o["id"] == ro_id)


def add_photo(ro_id, who=POOJA, data=JPEG, status=200):
    return post("/api/photos", who, {"ro_id": ro_id, "image": base64.b64encode(data).decode()}, status)


def notes(who=MANAGER):
    return [i for i in get("/api/roles", who)["todo"]["manager"] if i["kind"] == "note"]


def test_a_note_reaches_the_service_manager():
    fresh()
    said = "Customer on 1013 asked us to look at the wipers too"
    sent = post("/api/notes", POOJA, {"text": said})
    assert sent["ro_id"] == "RO-1013"
    (waiting,) = notes()
    assert (waiting["notice_id"], waiting["ro_id"], waiting["text"], waiting["technician"]) == (sent["notice_id"], "RO-1013", said, "Pooja")
    assert "Pooja Rao" in waiting["title"] and "RO-1013" in waiting["title"]
    assert all(i["kind"] != "note" for i in get("/api/roles", POOJA)["todo"]["technician"]), "it does not wait on the technician"
    assert notes(PARTS) == [], "the parts counter is not sent it"
    top = get("/api/log")[0]
    assert top["kind"] == "note_sent" and top["detail"] == {"ro_id": "RO-1013", "technician": "Pooja", "by": "Pooja Rao", "text": said}
    heard = get("/api/feed")["items"][0]
    assert heard["kind"] == "note" and "Pooja Rao" in heard["text"] and said in heard["text"]
    post(f"/api/notices/{sent['notice_id']}/done", POOJA, status=403)
    post(f"/api/notices/{sent['notice_id']}/done", PARTS, status=403)
    assert len(notes()) == 1
    post(f"/api/notices/{sent['notice_id']}/done", MANAGER)
    assert notes() == []


def test_a_note_is_filed_with_the_job_it_names():
    day = fresh()
    assert post("/api/notes", POOJA, {"text": "RO-1024 customer wants a call before we start"})["ro_id"] == "RO-1024", "another job, named by number"
    open_jobs = {}
    for o in day["orders"]:
        if o["status"] != "done":
            open_jobs.setdefault(o["technician"], []).append(o["id"])
    busy = next(t for t, jobs in open_jobs.items() if len(jobs) > 1)
    sent = post("/api/notes", tech(busy), {"text": "Need a second pair of hands after lunch"})
    assert sent["ro_id"] is None, "it fits more than one of their jobs, so it has none"
    filed = {n["notice_id"]: n for n in notes()}
    assert filed[sent["notice_id"]]["ro_id"] is None and filed[sent["notice_id"]]["technician"] == busy


def test_only_a_technician_sends_a_note():
    day = fresh()
    post("/api/notes", MANAGER, {"text": "A note to myself"}, status=403)
    post("/api/notes", PARTS, {"text": "A note from the counter"}, status=403)
    post("/api/notes", tech("Nobody"), {"text": "Not on this day"}, status=401)
    for text in ("", "   ", "x" * 601):
        post("/api/notes", POOJA, {"text": text}, status=422)
    assert get("/api/day") == day and notes() == [] and all(e["kind"] != "note_sent" for e in get("/api/log"))


def test_a_photo_is_kept_with_its_job():
    fresh()
    assert order("RO-1013")["photos"] == []
    day = add_photo("RO-1013")["day"]
    assert [o["id"] for o in day["orders"]] and all(o["technician"] == "Pooja" for o in day["orders"]), "the technician is sent their own day back"
    (photo,) = order("RO-1013", POOJA)["photos"]
    assert (photo["by"], photo["at_min"]) == ("Pooja Rao", 150) and isinstance(photo["id"], str)
    for who in (MANAGER, PARTS, POOJA):
        assert order("RO-1013", who)["photos"] == [photo]
        r = client.get(f"/api/photos/{photo['id']}", headers=who)
        assert r.status_code == 200 and r.content == JPEG and r.headers["content-type"] == "image/jpeg"
    top = get("/api/log")[0]
    assert top["kind"] == "photo_added" and top["detail"] == {"ro_id": "RO-1013", "technician": "Pooja", "by": "Pooja Rao", "photo_id": photo["id"]}
    heard = get("/api/feed")["items"][0]
    assert heard["kind"] == "photo" and heard["ro_id"] == "RO-1013" and "Pooja Rao" in heard["text"]


def test_a_photo_must_be_a_small_jpeg():
    day = fresh()
    add_photo("RO-1013", data=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, status=422)
    add_photo("RO-1013", data=JPEG[:4] + b"\x00" * (LIMIT - 3), status=422)
    post("/api/photos", POOJA, {"ro_id": "RO-1013", "image": "not base64 at all !!"}, status=422)
    add_photo("RO-9999", MANAGER, status=403)
    add_photo("RO-9999", status=404)
    assert get("/api/day") == day, "a refused photo keeps nothing"
    for _ in range(3):
        add_photo("RO-1013", data=JPEG[:4] + b"\x00" * (LIMIT - 4))  # exactly at the limit
    assert "three" in add_photo("RO-1013", status=409)["detail"]
    assert len(order("RO-1013")["photos"]) == 3


def test_a_photo_is_for_the_people_on_the_job():
    fresh()
    add_photo("RO-1013", tech("Diya"), status=403)
    add_photo("RO-1013", PARTS, status=403)
    photo = add_photo("RO-1013")["day"]["orders"]
    photo = next(o for o in photo if o["id"] == "RO-1013")["photos"][0]["id"]
    assert client.get(f"/api/photos/{photo}", headers=tech("Diya")).status_code == 403
    assert client.get(f"/api/photos/{photo}").status_code == 401
    assert client.get("/api/photos/0000000000000000", headers=MANAGER).status_code == 404
    assert all(o["id"] != "RO-1013" for o in get("/api/day", tech("Diya"))["orders"]), "nor is another technician sent the job"


def test_photos_go_with_the_day():
    fresh()
    add_photo("RO-1013")
    photo = order("RO-1013")["photos"][0]["id"]
    fresh()
    assert order("RO-1013")["photos"] == []
    assert client.get(f"/api/photos/{photo}", headers=MANAGER).status_code == 404


class StandIn:
    """Takes the place of a real vision model in tests. Answers whatever it was told to, and keeps what it was sent."""
    name, label, problem = "stand-in", "Stand-in", None

    def __init__(self, answer, problem=None):
        self.answer, self.problem, self.sent = answer, problem, []

    def __call__(self, system, user, schema, image=None):
        self.sent.append((json.loads(user), image))
        return self.answer


def test_a_photo_reading_is_put_to_a_person(monkeypatch):
    fresh()
    add_photo("RO-1013")
    job = order("RO-1013")
    photo = job["photos"][0]["id"]
    seen = StandIn({"label": "GASKET KIT 2.0L 06H-121-026", "part_id": "WTR-GSK", "sure": True})
    monkeypatch.setattr(llm, "viewer", lambda: seen)
    assert get("/api/intake/info", POOJA)["reads_photos"] is True
    before = get("/api/day")
    got = post(f"/api/photos/{photo}/read", POOJA)
    assert (got["kind"], got["ro_id"], got["part_id"], got["quote"]) == ("missing_part", "RO-1013", "WTR-GSK", "GASKET KIT 2.0L 06H-121-026")
    assert got["part_name"] == next(p["name"] for p in job["parts"] if p["part_id"] == "WTR-GSK") and got["read_by"] == "model: stand-in"
    (asked, image), = seen.sent
    assert image == JPEG, "the model is sent that photo"
    assert asked["repair_order"]["ro_id"] == "RO-1013" and [p["part_id"] for p in asked["parts_this_job_needs"]] == [p["part_id"] for p in job["parts"]]
    assert job["customer"] and job["customer"] not in json.dumps(asked), "the customer's name stays in the shop"
    assert get("/api/day") == before, "reading reports nothing"
    post(f"/api/photos/{photo}/read", tech("Diya"), status=403)


def test_a_photo_reading_is_checked(monkeypatch):
    fresh()
    add_photo("RO-1013")
    photo = order("RO-1013")["photos"][0]["id"]

    def read(answer, problem=None):
        monkeypatch.setattr(llm, "viewer", lambda: StandIn(answer, problem))
        return post(f"/api/photos/{photo}/read", POOJA)

    for answer, problem in (({"label": "BATTERY H6 AGM", "part_id": "BAT-H6", "sure": True}, None),      # not a part of this job
                            ({"label": "GASKET KIT", "part_id": "WTR-GSK", "sure": False}, None),        # the model is not sure
                            ({"label": "", "part_id": "WTR-GSK", "sure": True}, None),                   # nothing was read off it
                            ({"label": "GASKET KIT", "part_id": None, "sure": True}, None),
                            ("not an answer", None),
                            (None, "Stand-in is busy (too many requests right now)")):                   # the call failed
        got = read(answer, problem)
        assert got["kind"] == "unclear" and got["why_unclear"] and got["part_id"] is None, answer
    assert "busy" in got["fell_back_because"], "what went wrong with the provider is kept beside the reading"
    post("/api/shortages", POOJA, {"ro_id": "RO-1013", "part_id": "WTR-GSK"})
    got = read({"label": "GASKET KIT 2.0L", "part_id": "WTR-GSK", "sure": True})
    assert got["kind"] == "unclear" and "already" in got["why_unclear"]
    monkeypatch.setattr(llm, "viewer", lambda: None)
    assert get("/api/intake/info", POOJA)["reads_photos"] is False
    assert "photo" in post(f"/api/photos/{photo}/read", POOJA, status=409)["detail"].lower()
