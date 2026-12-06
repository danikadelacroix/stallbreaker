"""A new repair order, and when it can be ready (spec 142).

A car that comes in during the day is given the earliest place where a technician with the skill
and a bay of the right kind are both free. No job already planned moves, and the shelf's stock
stays with the jobs that were planned first. The place is checked by the planner's own checker
before it is kept. The solver takes the order into account the next time it makes a plan.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shopcore import Assign, Bay, Job, Plan, Shop, Tech, validate  # noqa: E402

from . import db, repo  # noqa: E402

CLOSE_MIN = 600  # 18:00: a job must finish by then to have a place today


class OrderError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def job_types(conn):
    """What the shop does, with the time each job takes and the parts it uses."""
    name = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM parts")}
    kits = {}
    for r in conn.execute("SELECT * FROM job_type_parts ORDER BY part_id"):
        kits.setdefault(r["code"], []).append({"part_id": r["part_id"], "name": name[r["part_id"]], "qty": r["qty"]})
    return [{"code": r["code"], "description": r["description"], "minutes": r["minutes"], "parts": kits.get(r["code"], [])}
            for r in conn.execute("SELECT * FROM job_types ORDER BY rowid")]


def _taken(conn, now):
    """When each technician and each bay is busy from now on: the planned jobs, and cars stopped for a part."""
    taken = {}
    for r in conn.execute("SELECT * FROM assignments WHERE end_min > ?", (now,)):
        for who in (r["tech_id"], r["bay_id"]):
            taken.setdefault(who, []).append((r["start_min"], r["end_min"]))
    for r in conn.execute("SELECT * FROM segments WHERE end_min > ?", (now,)):
        for who in ((r["tech_id"], r["bay_id"]) if r["kind"] == "done" else (r["bay_id"],)):
            taken.setdefault(who, []).append((r["start_min"], r["end_min"]))
    return taken


def _place(conn, kind, now):
    """The earliest start from now with a technician and a bay both free for the whole job, or None when there is none
    today. The earliest start is always now or the minute something a suitable technician or bay was doing ends."""
    skills = {r["id"]: json.loads(r["skills"]) for r in conn.execute("SELECT id, skills FROM technicians ORDER BY rowid")}
    techs = [t for t, has in skills.items() if kind["skill"] in has]
    bays = [r["id"] for r in conn.execute("SELECT id, kind FROM bays ORDER BY rowid") if r["kind"] in json.loads(kind["bay_kinds"])]
    taken = _taken(conn, now)
    free = lambda who, start, end: all(e <= start or s >= end for s, e in taken.get(who, []))
    load = lambda who: sum(e - max(s, now) for s, e in taken.get(who, []))  # the work they still have today
    for start in sorted({now} | {e for who in techs + bays for _s, e in taken.get(who, [])}):
        end = start + kind["minutes"]
        if end > CLOSE_MIN:
            break
        tech = min((t for t in techs if free(t, start, end)), key=load, default=None)  # of those free, whoever has the least still to do
        bay = next((b for b in bays if free(b, start, end)), None)
        if tech and bay:
            return start, end, tech, bay, taken
    return None


def _short(conn, kind, now):
    """The parts this job would be left without: the shelf first serves every order already planned (rule 3)."""
    left = {}
    repo.peg(conn, now, left=left)
    name = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM parts")}
    return [{"part_id": r["part_id"], "name": name[r["part_id"]]}
            for r in conn.execute("SELECT * FROM job_type_parts WHERE code = ? ORDER BY part_id", (kind["code"],)) if left.get(r["part_id"], 0) < r["qty"]]


def quote(conn, job_code, promise_min=None):
    """When a job of this type could be ready, and with whom. Changes nothing. Raises LookupError for a job the shop does not do."""
    kind = conn.execute("SELECT * FROM job_types WHERE code = ?", (job_code,)).fetchone()
    if kind is None:
        raise LookupError(job_code)
    now = db.get_meta(conn, "now_min", 0)
    place = _place(conn, kind, now)
    start, end, tech, bay, _ = place or (None, None, None, None, None)
    full = conn.execute("SELECT name FROM technicians WHERE id = ?", (tech,)).fetchone() if tech else None
    return {"job_code": kind["code"], "description": kind["description"], "minutes": kind["minutes"],
            "start_min": start, "ready_min": end, "technician": tech, "technician_name": full["name"] if full else None, "bay": bay,
            "short": _short(conn, kind, now), "promise_min": promise_min,
            "late_min": max(0, end - promise_min) if promise_min is not None and end is not None else None}


def _next_id(conn):
    numbers = [int(r["id"][3:]) for r in conn.execute("SELECT id FROM repair_orders") if r["id"][3:].isdigit()]
    return f"RO-{max(numbers, default=1000) + 1}"


def add(conn, customer, vehicle, job_code, promise_min, by):
    """Add the order at the place the quote names now. Returns that quote with the order's number."""
    customer, vehicle = " ".join(customer.split()), " ".join(vehicle.split())
    if not customer or not vehicle:
        raise OrderError(422, "A repair order needs the customer's name and the vehicle.")
    now = db.get_meta(conn, "now_min", 0)
    if promise_min < now:
        raise OrderError(422, f"The promised time is before now ({repo.clock(now)}).")
    kind = conn.execute("SELECT * FROM job_types WHERE code = ?", (job_code,)).fetchone()
    if kind is None:
        raise OrderError(422, f"The shop does not do a job {job_code}.")
    answer = quote(conn, job_code, promise_min)
    place = _place(conn, kind, now)
    if place is None:
        raise OrderError(409, f"No technician and bay are free for {kind['description'].lower()} before the shop closes at 18:00.")
    start, end, tech, bay, taken = place
    ro_id = _next_id(conn)
    shop = Shop(tuple(Tech(r["id"], frozenset(json.loads(r["skills"]))) for r in conn.execute("SELECT * FROM technicians ORDER BY rowid")),
                tuple(Bay(r["id"], r["kind"]) for r in conn.execute("SELECT * FROM bays ORDER BY rowid")))
    job = Job(ro_id, kind["description"], kind["minutes"], kind["skill"], tuple(json.loads(kind["bay_kinds"])), due=promise_min, release=now)
    try:  # the planner's own checker, with everything else on the day as time that is already taken (rule 8)
        validate(shop, [job], Plan(assign={ro_id: Assign(start, end, tech, bay)}), now=now,
                 blocks=tuple((who, s, e) for who, spans in taken.items() for s, e in spans))
    except AssertionError as e:
        raise OrderError(409, f"That place did not pass the planner's check: {e}.")
    conn.execute("INSERT INTO repair_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (ro_id, vehicle, kind["code"], kind["description"], kind["minutes"], kind["skill"], kind["bay_kinds"], now, promise_min,
                  kind["roll_out_min"], kind["set_up_min"], customer))
    for r in conn.execute("SELECT * FROM job_type_parts WHERE code = ?", (kind["code"],)).fetchall():
        conn.execute("INSERT INTO ro_parts VALUES (?, ?, ?)", (ro_id, r["part_id"], r["qty"]))
    conn.execute("INSERT INTO assignments VALUES (?, ?, ?, ?, ?)", (ro_id, start, end, tech, bay))
    conn.execute("INSERT INTO added_orders VALUES (?, ?, ?)", (ro_id, now, by))
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'order_added', ?)", (now, json.dumps({
        "ro_id": ro_id, "customer": customer, "vehicle": vehicle, "description": kind["description"], "technician": tech, "bay": bay,
        "start_min": start, "end_min": end, "promise_min": promise_min, "short": answer["short"], "by": by})))
    db.bump_plan_version(conn)  # the day has one more job: a plan drafted without it is drafted again
    return {**answer, "ro_id": ro_id}
