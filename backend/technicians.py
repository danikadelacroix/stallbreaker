"""Technicians: who is on what, and who is free (spec 136).

Each technician's day as stretches of work, what they are doing this minute, and how much of the
day is still open. Nothing here changes the day.
"""
from . import repo, today

KIND = {"done": "done", "in_progress": "working", "scheduled": "to_come", "unplanned": "to_come"}


def _kind(order, now):
    """A job stopped for a part is waiting once it has started; before that it is still to come."""
    if order["status"] == "waiting_for_part":
        return "waiting_for_part" if order["start_min"] <= now else "to_come"
    return KIND[order["status"]]


def _blocks(day, who):
    """Every stretch of one technician's work, in time order (rules 4, 7)."""
    now, orders = day["now_min"], {o["id"]: o for o in day["orders"]}
    # A started job past its planned end is still being worked on: its stretch runs to now (spec 139 rule 5).
    out = [{"ro_id": o["id"], "description": o["description"], "bay": o["bay"], "start_min": o["start_min"],
            "end_min": max(o["end_min"], now) if o["over_min"] else o["end_min"], "kind": _kind(o, now), "late": o["late"], "over": o["over_min"] > 0}
           for o in day["orders"] if o["technician"] == who and o["start_min"] is not None]
    # What they did on a job before it stopped for its part stays theirs, whoever finishes it. A hold has no technician.
    out += [{"ro_id": s["ro_id"], "description": orders[s["ro_id"]]["description"], "bay": s["bay"], "start_min": s["start_min"], "end_min": s["end_min"],
             "kind": "done" if s["end_min"] <= now else "working", "late": False, "over": False}
            for s in day["segments"] if s["kind"] == "done" and s["technician"] == who]
    return sorted(out, key=lambda b: (b["start_min"], b["end_min"], b["ro_id"]))


def _one(day, tech):
    now, closes = day["now_min"], day["horizon_min"]
    orders = {o["id"]: o for o in day["orders"]}
    mine = [o for o in day["orders"] if o["technician"] == tech["id"]]
    blocks = _blocks(day, tech["id"])
    stuck = next((b for b in blocks if b["kind"] == "waiting_for_part"), None)
    busy = next((b for b in blocks if b["kind"] == "working" and (b["over"] or b["start_min"] <= now < b["end_min"])), None)
    here = stuck or busy
    ahead = next((b for b in blocks if b["kind"] == "to_come" and b["start_min"] >= now), None)
    return {
        "id": tech["id"], "name": tech["name"], "skills": tech["skills"],
        "state": "waiting_for_part" if stuck else "working" if busy else "free",
        "current": {"ro_id": here["ro_id"], "description": here["description"], "bay": here["bay"],
                    "until_min": today.part_due(orders[here["ro_id"]]) if stuck else orders[here["ro_id"]]["end_min"],
                    "over_min": 0 if stuck else orders[here["ro_id"]]["over_min"]} if here else None,
        "next": {"ro_id": ahead["ro_id"], "description": ahead["description"], "bay": ahead["bay"], "start_min": ahead["start_min"]} if ahead else None,
        "jobs_total": len(mine), "jobs_done": sum(o["status"] == "done" for o in mine),
        "booked_min": sum(b["end_min"] - b["start_min"] for b in blocks),
        "free_min": closes - now - sum(max(0, min(b["end_min"], closes) - max(b["start_min"], now)) for b in blocks),
        "late": sum(o["late"] for o in mine),
        "blocks": blocks,
    }


def run(conn):
    day = repo.day(conn)
    people = [_one(day, t) for t in day["technicians"]]
    return {"now_min": day["now_min"], "closes_min": day["horizon_min"],
            "counts": {s: sum(p["state"] == s for p in people) for s in ("working", "waiting_for_part", "free")},
            "technicians": people}
