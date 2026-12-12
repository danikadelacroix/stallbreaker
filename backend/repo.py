"""Read the database into the engine's own types, and into plain dicts for the API."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shopcore import Assign, Bay, Job, Plan, Shop, Tech  # noqa: E402

from . import claims, db, marks  # noqa: E402


def clock(minutes):
    return f"{8 + minutes // 60:02d}:{minutes % 60:02d}"


def _active_arrivals(sourced, replacing=None):
    arrivals = {}
    for row in sourced:
        if row["state"] == "received":
            continue
        if (row["ro_id"], row["part_id"]) != replacing:
            arrivals[row["ro_id"]] = max(arrivals.get(row["ro_id"], 0), row["arrives_min"])
    return arrivals


def load_engine(conn, replacing=None):
    """Shop, jobs and the current plan, as the solver expects them, plus what must stay put:
    the remaining work of cars waiting in their bay (pinned), the bays they are blocking, and
    the bay and technician still busy rolling a car out. A car that was rolled out is an
    ordinary job again: it can go in any suitable bay once its part is here."""
    techs = tuple(Tech(r["id"], frozenset(json.loads(r["skills"]))) for r in conn.execute("SELECT * FROM technicians ORDER BY rowid"))
    bays = tuple(Bay(r["id"], r["kind"]) for r in conn.execute("SELECT * FROM bays ORDER BY rowid"))
    arrivals = _active_arrivals(conn.execute("SELECT * FROM sourced"), replacing)
    jobs = [Job(r["id"], r["description"], r["minutes"], r["skill"], tuple(json.loads(r["bay_kinds"])), due=r["promise_min"], release=max(r["release_min"], arrivals.get(r["id"], 0)),
                roll_out=r["roll_out_min"], set_up=r["set_up_min"])
            for r in conn.execute("SELECT * FROM repair_orders ORDER BY id")]
    assign = {r["ro_id"]: Assign(r["start_min"], r["end_min"], r["tech_id"], r["bay_id"]) for r in conn.execute("SELECT * FROM assignments")}
    pinned = frozenset(r["ro_id"] for r in conn.execute("SELECT DISTINCT ro_id FROM segments WHERE kind = 'hold'"))
    # A job somebody has started stays where it is (spec 139 rule 8), unless it has stopped for a part: that one is re-planned.
    pinned |= marks.started_and_open(conn) - {ro for ro, _ in parts_blocked(conn)}
    blocks = tuple((r["bay_id"], r["start_min"], r["end_min"]) for r in conn.execute("SELECT * FROM segments WHERE kind = 'hold'"))
    for r in conn.execute("SELECT * FROM segments WHERE kind = 'done'"):
        blocks += ((r["bay_id"], r["start_min"], r["end_min"]), (r["tech_id"], r["start_min"], r["end_min"]))
    return Shop(techs, bays), jobs, Plan(assign=assign), pinned, blocks


def status_of(start, end, now):
    if end <= now:
        return "done"
    if start < now:  # a job that starts this minute has not been taken apart yet
        return "in_progress"
    return "scheduled"


def reported_shortages(conn):
    return {(r["ro_id"], r["part_id"]) for r in conn.execute("SELECT ro_id, part_id FROM reported_shortages")}


def shortage_reviews(conn):
    return {(r["ro_id"], r["part_id"]): r["review_reason"] for r in
            conn.execute("SELECT ro_id, part_id, review_reason FROM reported_shortages WHERE review_reason IS NOT NULL")}


def parts_blocked(conn):
    requests = {(r["ro_id"], r["part_id"]): r["state"] for r in conn.execute("SELECT ro_id, part_id, state FROM sourced")}
    return {key for key, state in requests.items() if state != "received"} | {
        key for key in reported_shortages(conn) if requests.get(key) != "received"
    }


def peg(conn, now, planned=None, covered=None, left=None):
    """Hand out the home store's stock to the jobs that were open when it was counted, in the
    order they start. Jobs that have finished since still used their parts, so they count against
    the shelf, but only jobs still open now are flagged.

    Returns {(ro_id, part_id): reason} for every need that cannot be met: 'out_of_stock' when the
    shelf is empty, 'claimed_by_earlier_jobs' when earlier jobs today will use what is there.
    Parts already ordered for a job are skipped. Pass a dict as `left` to be given what stays on
    the shelf once every job has taken its parts."""
    shelf = {r["part_id"]: r["on_hand"] for r in conn.execute("SELECT part_id, on_hand FROM stock WHERE store_id = (SELECT id FROM stores WHERE is_home = 1)")}
    start_stock = dict(shelf)
    ordered = {(r["ro_id"], r["part_id"]) for r in conn.execute("SELECT ro_id, part_id FROM sourced")}
    if covered:
        ordered.add(covered)
    reported = reported_shortages(conn)
    short = {}
    rows = conn.execute("""SELECT p.ro_id, p.part_id, p.qty, a.start_min FROM ro_parts p JOIN assignments a ON a.ro_id = p.ro_id
                           WHERE a.end_min > ? ORDER BY a.start_min, p.ro_id, p.part_id""", (db.get_meta(conn, "stock_counted_min", 0),)).fetchall()
    # An order added during the day comes after every order that was planned before it, whenever it runs (spec 142 rule 3).
    added = {r["ro_id"]: n for n, r in enumerate(conn.execute("SELECT ro_id FROM added_orders ORDER BY rowid"), 1)}
    said = marks.of_day(conn)  # a job is finished when somebody said so (spec 139)
    # A job whose planned time has passed is not finished if it never had its part: that one stays short (spec 152 rule 1).
    finished = {ro for ro, m in said.items() if m["done_min"] is not None}
    if planned is not None or added:
        start = lambda r: planned[r["ro_id"]]["start_min"] if planned is not None else r["start_min"]
        rows = sorted(rows, key=lambda r: (added.get(r["ro_id"], 0), start(r), r["ro_id"], r["part_id"]))
    for r in rows:
        key = (r["ro_id"], r["part_id"])
        if key in ordered:
            continue
        if key in reported:
            if r["ro_id"] not in finished:
                short[key] = "reported_missing"
        elif shelf.get(r["part_id"], 0) >= r["qty"]:
            shelf[r["part_id"]] -= r["qty"]
        elif r["ro_id"] not in finished:
            short[key] = "out_of_stock" if start_stock.get(r["part_id"], 0) < r["qty"] else "claimed_by_earlier_jobs"
    if left is not None:
        left.update(shelf)
    return short


def day(conn):
    """Everything the schedule board needs, in one response."""
    now = db.get_meta(conn, "now_min", 0)
    home = conn.execute("SELECT * FROM stores WHERE is_home = 1").fetchone()
    stock = {(r["store_id"], r["part_id"]): r["on_hand"] for r in conn.execute("SELECT * FROM stock")}
    part_name = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM parts")}
    sourced = {(r["ro_id"], r["part_id"]): r for r in conn.execute("SELECT * FROM sourced")}
    arrivals = _active_arrivals(sourced.values())
    segments = [{"ro_id": r["ro_id"], "kind": r["kind"], "start_min": r["start_min"], "end_min": r["end_min"], "technician": r["tech_id"], "bay": r["bay_id"]}
                for r in conn.execute("SELECT * FROM segments ORDER BY id")]
    stalled = {s["ro_id"] for s in segments}  # taken apart, then stopped for a part (waiting in the bay, or rolled out)
    unreceived = {ro for (ro, _), r in sourced.items() if r["state"] != "received"}  # ordered, and nobody has said it is here
    shortfalls = peg(conn, now)
    reported = reported_shortages(conn)
    reviews = shortage_reviews(conn)
    needs = {}
    for r in conn.execute("SELECT * FROM ro_parts ORDER BY part_id"):
        key = (r["ro_id"], r["part_id"])
        src = sourced.get(key)
        needs.setdefault(r["ro_id"], []).append({
            "part_id": r["part_id"], "name": part_name[r["part_id"]], "qty": r["qty"],
            "on_hand_home": stock.get((home["id"], r["part_id"]), 0),
            "sourced_from": src["source_name"] if src else None, "arrives_min": src["arrives_min"] if src else None,
            "reported_missing": key in reported and (src is None or src["state"] != "received"),
            "parts_review": reviews.get(key) == "", "shortfall": shortfalls.get(key)})
    assign = {r["ro_id"]: r for r in conn.execute("SELECT * FROM assignments")}
    shots = {}  # the photos taken of each job, oldest first (spec 140); the pictures themselves are asked for one by one
    for r in conn.execute("SELECT id, ro_id, at_min, by_name FROM photos ORDER BY rowid"):
        shots.setdefault(r["ro_id"], []).append({"id": r["id"], "at_min": r["at_min"], "by": r["by_name"]})
    orders = []
    for r in conn.execute("SELECT * FROM repair_orders ORDER BY id"):
        a = assign.get(r["id"])
        orders.append({
            "id": r["id"], "customer": r["customer"], "vehicle": r["vehicle"], "description": r["description"], "minutes": r["minutes"], "skill": r["skill"],
            "release_min": max(r["release_min"], arrivals.get(r["id"], 0)), "vehicle_ready_min": r["release_min"],
            "promise_min": r["promise_min"], "parts": needs.get(r["id"], []),
            "roll_out_min": r["roll_out_min"], "set_up_min": r["set_up_min"],
            "start_min": a["start_min"] if a else None, "end_min": a["end_min"] if a else None,
            "technician": a["tech_id"] if a else None, "bay": a["bay_id"] if a else None,
            # A job cannot get past its start without an ordered part that never arrived (spec 118 rule 3).
            # Nor without a part that is on no shelf and that nobody ordered: the clock passing does not do the work (spec 152 rule 1).
            "status": ("waiting_for_part" if (r["id"] in stalled and now < a["start_min"]) or (
                now >= a["start_min"] and (r["id"] in unreceived or any(p["reported_missing"] for p in needs.get(r["id"], [])))) or (
                now > a["start_min"] and any(p["shortfall"] for p in needs.get(r["id"], [])))
                       else status_of(a["start_min"], a["end_min"], now)) if a else "unplanned",
            "late": bool(a and a["end_min"] > r["promise_min"]),
            "stuck_since_min": None,
            "short_of_parts": any(p["shortfall"] or p["reported_missing"] for p in needs.get(r["id"], [])),
            "parts_blocked": r["id"] in unreceived or any(p["reported_missing"] for p in needs.get(r["id"], [])),
            "photos": shots.get(r["id"], []),
        })
    for o in orders:  # a job still waiting after its planned start cannot finish when planned: the whole job is still to do (spec 152 rule 2)
        if o["status"] == "waiting_for_part" and o["start_min"] is not None and now >= o["start_min"] and o["id"] not in stalled:
            o["stuck_since_min"] = o["start_min"]
            o["late"] = o["late"] or now + (o["end_min"] - o["start_min"]) > o["promise_min"]
    marks.apply(orders, marks.of_day(conn), now)  # what people said about a job comes before what the clock assumes (spec 139)
    requests = claims.of_day(conn, now, orders)
    for o in orders:
        for p in o["parts"]:
            p["request"] = requests.get((o["id"], p["part_id"]))  # None: nothing has been ordered for this part
    planned = [o for o in orders if o["end_min"] is not None]
    return {
        "store": {"id": home["id"], "name": home["name"]},
        "sister_stores": [{"id": r["id"], "name": r["name"], "shuttle_minutes": r["shuttle_minutes"]} for r in conn.execute("SELECT * FROM stores WHERE is_home = 0 ORDER BY shuttle_minutes")],
        "now_min": now, "day_start_clock": "08:00", "horizon_min": 600,
        # Whether the shop's clock runs by itself, and how fast (spec 154 rule 3).
        "clock": {"running": bool(db.get_meta(conn, "clock_run")),
                  "speed": (db.get_meta(conn, "clock_run") or {}).get("speed") or db.get_meta(conn, "clock_speed", 1)},
        "autonomy": db.get_meta(conn, "autonomy", "act"),  # how much StallBreaker does on its own (spec 155 rule 1)
        "plan_version": db.get_meta(conn, "plan_version", 1),
        "staff": [{"id": r["id"], "name": r["name"], "role": r["role"]} for r in conn.execute("SELECT * FROM staff ORDER BY rowid")],
        "technicians": [{"id": r["id"], "name": r["name"], "skills": json.loads(r["skills"])} for r in conn.execute("SELECT * FROM technicians ORDER BY rowid")],
        "bays": [{"id": r["id"], "name": r["name"], "kind": r["kind"]} for r in conn.execute("SELECT * FROM bays ORDER BY rowid")],
        "orders": orders,
        "segments": segments,
        "open_proposal_id": (conn.execute("SELECT public_id FROM proposals WHERE status = 'open' AND plan_version = ? ORDER BY id DESC LIMIT 1",
                                          (db.get_meta(conn, "plan_version", 1),)).fetchone() or [None])[0],
        "summary": {
            "orders": len(orders),
            "done": sum(o["status"] == "done" for o in orders),
            "in_progress": sum(o["status"] == "in_progress" for o in orders),
            "waiting_for_part": sum(o["status"] == "waiting_for_part" for o in orders),
            "scheduled": sum(o["status"] == "scheduled" for o in orders),
            "promises_at_risk": sum(o["late"] for o in planned),
            "requests_to_chase": sum(r["chase"] is not None for r in requests.values()),
            "last_finish_min": max((o["end_min"] for o in planned), default=0),
        },
    }
