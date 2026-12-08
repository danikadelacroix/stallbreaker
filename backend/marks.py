"""A job is started and finished by a person (spec 139).

The plan says when a job should run. Whether it has started, and whether it is done, is said by
the technician on it or by the service manager, once each, and kept with the time and who said
it. A job nobody has marked is taken to follow the plan. Nothing here changes the plan.
"""
import json


def clock(minutes):
    return f"{8 + minutes // 60:02d}:{minutes % 60:02d}"


class MarkError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def of_day(conn):
    """Every mark of the day, by repair order."""
    return {r["ro_id"]: dict(r) for r in conn.execute("SELECT * FROM job_marks")}


def apply(orders, marks, now):
    """Put what people said onto the day's orders (rules 4 to 7). `orders` already carry the status the plan and the
    clock give them; a mark overrides it. Changes the orders in place."""
    for o in orders:
        m = marks.get(o["id"])
        o["started_min"], o["done_min"], o["over_min"] = (m["started_min"], m["done_min"], 0) if m else (None, None, 0)
        if not m or o["end_min"] is None:
            continue
        if m["done_min"] is not None:
            o["status"], o["late"] = "done", m["done_min"] > o["promise_min"]
        elif o["status"] != "waiting_for_part":  # a started job that stops for a part waits, as before
            o["status"], o["over_min"] = "in_progress", max(0, now - o["end_min"])
            o["late"] = max(o["end_min"], now) > o["promise_min"]
    # While a technician's started job runs over, their later jobs have not started, whatever the clock says (rule 6).
    over = {o["technician"]: o for o in orders if o["over_min"] > 0}
    for o in orders:
        held = over.get(o["technician"])
        if held and o is not held and o["started_min"] is None and o["start_min"] is not None \
                and o["start_min"] >= held["end_min"] and o["status"] in ("in_progress", "done"):
            o["status"] = "scheduled"


def _log(conn, now, kind, order, by, **extra):
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, ?, ?)",
                 (now, kind, json.dumps({"ro_id": order["id"], "technician": order["technician"], **({"by": by} if by else {}), **extra})))


def start(conn, order, now, by=None):
    """The job has been started. `order` is the job as the day shows it. Returns whether anything changed. Does not commit."""
    ro = order["id"]
    if order["started_min"] is not None:
        return False
    if order["start_min"] is None:
        raise MarkError(409, f"{ro} is not planned yet.")
    if now < order["start_min"]:
        raise MarkError(409, f"{ro} starts at {clock(order['start_min'])}. It cannot be started before then.")
    if order["status"] == "waiting_for_part" or order["short_of_parts"] or order["parts_blocked"]:
        raise MarkError(409, f"{ro} is waiting for a part. Report it missing, or start once it is here.")
    open_job = conn.execute("SELECT m.ro_id FROM job_marks m JOIN assignments a ON a.ro_id = m.ro_id WHERE m.done_min IS NULL AND a.tech_id = ?",
                            (order["technician"],)).fetchone()
    if open_job:  # one job at a time: the one under way is finished first (spec 152 rule 4)
        raise MarkError(409, f"{open_job['ro_id']} is still under way. Mark it done before starting {ro}.")
    conn.execute("INSERT INTO job_marks (ro_id, started_min, started_by) VALUES (?, ?, ?)", (ro, now, by))
    _log(conn, now, "job_started", order, by)
    # A plan drafted before this that moves the job is no longer one to approve (rule 8): it is drafted again.
    for p in conn.execute("SELECT id, payload FROM proposals WHERE status = 'open'").fetchall():
        if any(c["ro_id"] == ro for opt in json.loads(p["payload"]).get("options", []) for c in opt.get("changes", [])):
            conn.execute("UPDATE proposals SET status = 'replaced' WHERE id = ?", (p["id"],))
    return True


def done(conn, order, now, by=None):
    """The job is finished. Returns whether anything changed. Does not commit."""
    ro = order["id"]
    if order["started_min"] is None:
        raise MarkError(409, f"{ro} has not been started. Start it first.")
    if order["done_min"] is not None:
        return False
    if order["status"] == "waiting_for_part":
        raise MarkError(409, f"{ro} is waiting for a part. It cannot be done before the part is here.")
    conn.execute("UPDATE job_marks SET done_min = ?, done_by = ? WHERE ro_id = ?", (now, by, ro))
    _log(conn, now, "job_done", order, by, planned_end_min=order["end_min"])
    return True


UNDO_MIN = 5  # how long a mark can be taken back, by the shop's clock (spec 145 rule 1)


def unstart(conn, order, now, by=None):
    """Take back that the job was started (spec 145 rules 1 to 3). Returns True. Does not commit."""
    ro = order["id"]
    if order["started_min"] is None:
        raise MarkError(409, f"{ro} has not been started. There is nothing to take back.")
    if order["done_min"] is not None:
        raise MarkError(409, f"{ro} is marked done. Take the done back first.")
    if now - order["started_min"] > UNDO_MIN:
        raise MarkError(409, f"{ro} was started at {clock(order['started_min'])}. A mark can be taken back for {UNDO_MIN} minutes.")
    conn.execute("DELETE FROM job_marks WHERE ro_id = ?", (ro,))
    _log(conn, now, "job_start_undone", order, by, started_min=order["started_min"])
    return True


def undone(conn, order, now, by=None):
    """Take back that the job is done: it is under way again. Returns True. Does not commit."""
    ro = order["id"]
    if order["done_min"] is None:
        raise MarkError(409, f"{ro} is not marked done. There is nothing to take back.")
    if now - order["done_min"] > UNDO_MIN:
        raise MarkError(409, f"{ro} was marked done at {clock(order['done_min'])}. A mark can be taken back for {UNDO_MIN} minutes.")
    other = conn.execute("SELECT m.ro_id FROM job_marks m JOIN assignments a ON a.ro_id = m.ro_id WHERE m.done_min IS NULL AND m.ro_id != ? AND a.tech_id = ?",
                         (ro, order["technician"])).fetchone()
    if other:  # one job at a time holds here too (spec 153 rule 6)
        raise MarkError(409, f"{other['ro_id']} is under way now. Take its start back before opening {ro} again.")
    conn.execute("UPDATE job_marks SET done_min = NULL, done_by = NULL WHERE ro_id = ?", (ro,))
    _log(conn, now, "job_done_undone", order, by, done_min=order["done_min"])
    return True


def started_and_open(conn):
    """Jobs somebody started and nobody finished: the planner leaves them where they are (rule 8)."""
    return {r["ro_id"] for r in conn.execute("SELECT ro_id FROM job_marks WHERE done_min IS NULL")}
