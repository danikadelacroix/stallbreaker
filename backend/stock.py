"""The parts shelf (spec 133).

For every part the shop keeps: how many are here, how many today's open jobs will use, what is
short, what is on its way, and what each sister store holds and could lend. Nothing is ordered
from here. The one thing that can be changed is a count that is wrong (spec 141).
"""
import json

from . import db, repo, sourcing

RANK = {"short": 0, "on_order": 1, "enough": 2}  # the order of the list (rule 4)


def _state(part):
    """Where one job's part is (rule 6)."""
    request = part["request"]
    if request:
        return "received" if request["state"] == "received" else "on_order"
    if part["reported_missing"]:
        return "reported"
    return "short" if part["shortfall"] else "on_shelf"


def count(conn, part_id, on_hand, by=None):
    """Correct how many of a part are on this shop's shelf (spec 141 rules 2 to 4). Returns whether the count changed.
    Raises LookupError for a part the shop does not keep."""
    part = conn.execute("SELECT name FROM parts WHERE id = ?", (part_id,)).fetchone()
    if part is None:
        raise LookupError(part_id)
    home = conn.execute("SELECT id FROM stores WHERE is_home = 1").fetchone()["id"]
    row = conn.execute("SELECT on_hand FROM stock WHERE store_id = ? AND part_id = ?", (home, part_id)).fetchone()
    was = row["on_hand"] if row else 0
    if was == on_hand:
        return False
    now = db.get_meta(conn, "now_min", 0)
    conn.execute("INSERT INTO stock (store_id, part_id, on_hand) VALUES (?, ?, ?) ON CONFLICT(store_id, part_id) DO UPDATE SET on_hand = excluded.on_hand",
                 (home, part_id, on_hand))
    db.set_meta(conn, "stock_counts", {**db.get_meta(conn, "stock_counts", {}), part_id: now}, commit=False)
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'stock_counted', ?)",
                 (now, json.dumps({"part_id": part_id, "part": part["name"], "was": was, "now": on_hand, **({"by": by} if by else {})})))
    db.bump_plan_version(conn)  # the shelf changed: a plan drafted before the count is drafted again
    return True


def run(conn):
    day = repo.day(conn)
    morning, counted = db.get_meta(conn, "stock_counted_min", 0), db.get_meta(conn, "stock_counts", {})
    left = {}
    repo.peg(conn, day["now_min"], left=left)  # what stays on the shelf once today's jobs have taken their parts
    jobs = {}
    for o in day["orders"]:
        if o["status"] == "done":
            continue
        for p in o["parts"]:
            on_its_way = p["request"] if p["request"] and p["request"]["state"] != "received" else None
            jobs.setdefault(p["part_id"], []).append({
                "ro_id": o["id"], "qty": p["qty"], "start_min": o["start_min"], "state": _state(p),
                "source_name": p["request"]["source_name"] if p["request"] else None,
                "arrives_min": on_its_way["arrives_min"] if on_its_way else None})
    shelf = {r["part_id"]: r["on_hand"] for r in conn.execute("SELECT part_id, on_hand FROM stock WHERE store_id = ?", (day["store"]["id"],))}
    parts = []
    for r in conn.execute("SELECT * FROM parts"):
        mine = sorted(jobs.get(r["id"], []), key=lambda j: (j["start_min"] is None, j["start_min"] or 0, j["ro_id"]))
        on_hand = shelf.get(r["id"], 0)
        short = sum(j["qty"] for j in mine if j["state"] in ("short", "reported"))
        coming = [j for j in mine if j["state"] == "on_order"]
        parts.append({
            "part_id": r["id"], "name": r["name"], "unit_cost": r["unit_cost"], "counted_min": counted.get(r["id"], morning),
            "status": "short" if short else "on_order" if coming else "enough",
            "on_hand": on_hand, "needed": sum(j["qty"] for j in mine), "spare": max(0, min(on_hand, left.get(r["id"], on_hand))),
            "short": short, "on_order": sum(j["qty"] for j in coming),
            "next_arrival_min": min((j["arrives_min"] for j in coming), default=None),
            "stores": [{"id": c["id"], "name": c["name"], "on_hand": c["on_hand"], "can_lend": c["available"],
                        "safe": c["available"] and c["safe"], "risk": c["risk"], "basis": c["risk_basis"]}
                       for c in sourcing.candidates(conn, r["id"], 1) if c["kind"] == "sister_store"],
            "jobs": mine,
        })
    parts.sort(key=lambda p: (RANK[p["status"]], p["name"]))
    return {"counted_min": morning, "now_min": day["now_min"], "parts": parts}
