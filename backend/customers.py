"""Customers: who is waiting, and who has been told (spec 135).

Every customer with a car in today, how the car stands against its promise, and whether the
service manager has told them about a new time. Nothing here changes the day, and nothing is
sent to anyone outside the shop.
"""
from . import notices, repo

CAR = {"done": "ready", "in_progress": "in_bay", "waiting_for_part": "waiting_for_part", "scheduled": "not_started", "unplanned": "not_planned"}


def _messages(conn):
    """The newest message for each order's customer that a later plan has not replaced (spec 125 rule 8)."""
    out = {}
    for r in conn.execute("SELECT * FROM notices WHERE kind = ? AND closed_because IS NULL ORDER BY id", (notices.CUSTOMER,)):
        out[r["ro_id"]] = {"notice_id": r["id"], "text": r["text"], "written_by": r["written_by"],
                           "drafted_min": r["created_min"], "told_min": r["done_min"]}
    return out


def run(conn):
    day = repo.day(conn)
    said = _messages(conn)
    rows = []
    for o in day["orders"]:
        m = said.get(o["id"])
        # Ready when somebody said the job was done (spec 139 rule 4); a job running over is not ready before now.
        ready = o["done_min"] if o["done_min"] is not None else max(o["end_min"], day["now_min"]) if o["over_min"] else o["end_min"]
        if o.get("stuck_since_min") is not None and o["done_min"] is None:
            # Still waiting for its part past its planned start: the whole job is still to do from now (spec 152 rule 2), as Today says.
            ready = max(ready, day["now_min"] + (o["end_min"] - o["start_min"]))
        rows.append({
            "ro_id": o["id"], "customer": o["customer"], "vehicle": o["vehicle"], "description": o["description"],
            "technician": o["technician"], "bay": o["bay"], "start_min": o["start_min"],
            "promise_min": o["promise_min"], "ready_min": ready,
            "late_min": max(0, ready - o["promise_min"]) if ready is not None else 0,
            "car": CAR[o["status"]],
            # On time in the plan but still short of a part: Today calls the same car "At risk" (spec 147 rule 5).
            "short_of_part": o["status"] != "done" and any(p["shortfall"] or p["reported_missing"] or (p["request"] or {}).get("chase") for p in o["parts"]),
            "tell": None if m is None else "told" if m["told_min"] is not None else "to_tell", "message": m})
    # To tell first, then the other late cars, then by promised time (rule 7).
    rows.sort(key=lambda c: (0 if c["tell"] == "to_tell" else 1 if c["late_min"] else 2, c["promise_min"], c["ro_id"]))
    count = lambda test: sum(1 for c in rows if test(c))
    return {
        "now_min": day["now_min"],
        "counts": {"total": len(rows), "ready": count(lambda c: c["car"] == "ready"), "waiting": count(lambda c: c["car"] != "ready"),
                   "late": count(lambda c: c["late_min"] > 0), "to_tell": count(lambda c: c["tell"] == "to_tell"),
                   "told": count(lambda c: c["tell"] == "told")},
        "customers": rows,
    }
