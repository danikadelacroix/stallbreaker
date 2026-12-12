"""StallBreaker watches the day and acts within the limits the service manager set (spec 155).

Each time the shop catches up with its clock (spec 154), the watcher looks for one thing to do, in
this order: a job that ran over, a part it can order ahead without touching the plan, news from a
source that the plan cannot absorb, a part reported missing, a job waiting past its start, and a
job about to start without its part. For a missing part it draws up the plans as a person asking
would. What happens next depends on how much the service manager lets it do:

- "off": it does nothing on its own.
- "plan": it draws up plans and leaves every decision to the service manager.
- "act": it also carries out a plan that trades nothing off (spec 109's rule in policy.py), and
  orders ahead what a safe source can bring in time within the spending limit. Each such action
  can be undone for a few shop minutes, while nothing else has changed the plan.

A job that ran over is re-timed whenever it is not "off": the work behind it cannot start on time,
so the board must say so, as it does for a part that came late (spec 127 rule 8).
"""
import json

from shopcore import Assign, Plan, replan, validate

from . import claims, db, notices, precheck, repo, stalls, words
from .repo import clock

NAME = "StallBreaker"  # who the log says did it
LEVELS = ("off", "plan", "act")
UNDO_MIN = 5  # shop minutes an action can be undone for
SOON_MIN = 30  # a job this close to its start without its part is planned now
SNAPSHOT = ("assignments", "sourced", "stock", "reported_shortages", "segments", "source_said", "early_offers", "proposals", "repair_orders")


def level(conn):
    return db.get_meta(conn, "autonomy", "act")


def set_level(conn, value):
    if value not in LEVELS:
        raise ValueError(value)
    db.set_meta(conn, "autonomy", value, commit=False)


def _marks(conn):
    """How far the log, the notices and the plans have got: an action can be undone only while nobody has added to them."""
    one = lambda q: conn.execute(q).fetchone()[0] or 0
    return {"log": one("SELECT MAX(id) FROM audit_log"), "notices": one("SELECT MAX(id) FROM notices"),
            "proposals": one("SELECT MAX(id) FROM proposals")}


def _snapshot(conn):
    return {"tables": {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in SNAPSHOT}, "marks": _marks(conn),
            "open_notices": [r["id"] for r in conn.execute("SELECT id FROM notices WHERE closed_because IS NULL")]}


def _record(conn, before, what, keys):
    """Keep what the day was before an action, so it can be undone (rule 7), and which parts it was about. Does not commit."""
    before = {**before, "after": _marks(conn), "keys": keys}
    conn.execute("INSERT INTO agent_actions (at_min, log_id, what, before, plan_version) VALUES (?, ?, ?, ?, ?)",
                 (db.get_meta(conn, "now_min", 0), before["after"]["log"], what, json.dumps(before), db.get_meta(conn, "plan_version", 1)))


def undoable(conn):
    """The actions that can still be undone, newest first: within the window, and nothing has happened since."""
    now, version, marks = db.get_meta(conn, "now_min", 0), db.get_meta(conn, "plan_version", 1), _marks(conn)
    return [{"id": r["id"], "at_min": r["at_min"], "what": r["what"]} for r in conn.execute(
        "SELECT * FROM agent_actions WHERE undone_min IS NULL AND plan_version = ? AND at_min >= ? ORDER BY id DESC", (version, now - UNDO_MIN))
        if json.loads(r["before"]).get("after") == marks]


def left_alone(conn):
    """The parts the service manager took back from StallBreaker by undoing what it did: it does not act on them again today."""
    return {tuple(k) for k in db.get_meta(conn, "agent_left", [])}


def undo(conn, action_id, by):
    """Put the day back as it was before the action (rule 7). Raises ValueError when it cannot be. Does not commit."""
    row = conn.execute("SELECT * FROM agent_actions WHERE id = ?", (action_id,)).fetchone()
    now = db.get_meta(conn, "now_min", 0)
    if row is None or row["undone_min"] is not None:
        raise ValueError("That has already been undone, or there is no such action.")
    before = json.loads(row["before"])
    if now - row["at_min"] > UNDO_MIN or row["plan_version"] != db.get_meta(conn, "plan_version", 1) or before.get("after") != _marks(conn):
        raise ValueError("Something else has happened in the day since, so this cannot be undone. Plan it again instead.")
    for table, rows in before["tables"].items():
        conn.execute(f"DELETE FROM {table}")
        for r in rows:
            conn.execute(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    marks = before["marks"]
    conn.execute("DELETE FROM notices WHERE id > ?", (marks["notices"],))  # nothing was added since: these are the action's own
    conn.execute("DELETE FROM audit_log WHERE id > ?", (marks["log"],))  # its log lines go, so nothing reads it as done
    if before["open_notices"]:  # what the action closed as replaced is open again
        conn.execute(f"UPDATE notices SET closed_because = NULL WHERE closed_because = 'replaced' AND id IN ({', '.join('?' * len(before['open_notices']))})",
                     before["open_notices"])
    conn.execute("UPDATE agent_actions SET undone_min = ? WHERE id = ?", (now, action_id))
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'agent_undone', ?)",
                 (now, json.dumps({"what": row["what"], "by": by})))
    left = sorted(left_alone(conn) | {tuple(k) for k in before.get("keys", [])})
    db.set_meta(conn, "agent_left", [list(k) for k in left], commit=False)  # the person has these now (rule 7)
    db.bump_plan_version(conn)


def _handled(conn, key):
    return key in db.get_meta(conn, "agent_done", [])


def _mark(conn, key):
    db.set_meta(conn, "agent_done", db.get_meta(conn, "agent_done", []) + [key], commit=False)


def ran_over(conn, notice):
    """A job under way runs over: it gets the extra minutes, and the work behind it is re-timed from now (rule 3).
    Returns whether anything changed. Does not commit."""
    ro, now = notice["ro_id"], db.get_meta(conn, "now_min", 0)
    detail = json.loads(conn.execute("SELECT detail FROM audit_log WHERE id = ?", (notice["log_id"],)).fetchone()["detail"])
    minutes = detail.get("minutes") or 0
    shop, jobs, live, pinned, blocks = repo.load_engine(conn)
    a = live.assign.get(ro)
    if not minutes or a is None or a.end <= now:
        return False
    conn.execute("UPDATE repair_orders SET minutes = minutes + ? WHERE id = ?", (minutes, ro))
    shop, jobs, _, pinned, blocks = repo.load_engine(conn)
    prev = Plan(assign={**live.assign, ro: Assign(a.start, a.end + minutes, a.tech, a.bay)})
    plan = replan(shop, jobs, prev, now, order=("late", "moves", "tard", "shift"), time_limit=stalls.SOLVE_SECONDS,
                  pinned=pinned | {ro}, blocks=blocks, deterministic=True)
    if plan is None:
        conn.execute("UPDATE repair_orders SET minutes = minutes - ? WHERE id = ?", (minutes, ro))
        return False
    validate(shop, jobs, plan, now, prev, None, pinned | {ro}, blocks)
    as_dict = stalls._as_dict
    stalls._apply_assignments(conn, {jid: as_dict(x) for jid, x in plan.assign.items()})
    changes = [{"ro_id": j.id, "description": j.desc, "due": j.due, "before": as_dict(live.assign[j.id]), "after": as_dict(plan.assign[j.id])}
               for j in jobs if j.id != ro and live.assign[j.id].start >= now and plan.assign[j.id] != live.assign[j.id]]
    vehicles = {r["id"]: r["vehicle"] for r in conn.execute("SELECT id, vehicle FROM repair_orders")}
    mine = next(j for j in jobs if j.id == ro)
    late = [c for c in changes if c["after"]["end_min"] > c["due"] and c["after"]["end_min"] > c["before"]["end_min"]]
    if a.end + minutes > mine.due >= a.end:
        late.append({"ro_id": ro, "due": mine.due, "after": {"end_min": a.end + minutes}})
    messages = [{"ro_id": c["ro_id"], "vehicle": vehicles[c["ro_id"]], "written_by": words.FIXED,
                 "text": words.customer_message(vehicles[c["ro_id"]], c["ro_id"], c["due"], c["after"]["end_min"], c["ro_id"] == ro)} for c in late]
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'ran_over_retimed', ?)", (now, json.dumps({
        "ro_id": ro, "minutes": minutes, "ends_min": a.end + minutes, "jobs_moved": [c["ro_id"] for c in changes],
        "missed_promises": sum(1 for j in jobs if plan.assign[j.id].end > j.due), "by": NAME})))
    notices.after_receipt(conn, logged.lastrowid, now, changes, None, messages)
    db.bump_plan_version(conn)
    return True


def _decision_needed(conn, p):
    """Whether the recommended plan trades something off, so a person must choose (rule 5)."""
    return bool(p["options"][0].get("needs_you"))


def _incidents(conn):
    """What needs a plan, most pressing first (rule 4): (key, how to plan it)."""
    day = repo.day(conn)
    now, orders = day["now_min"], {o["id"]: o for o in day["orders"]}
    out = []
    for (ro, part), news in claims.said(conn).items():  # a source's news the plan cannot absorb
        if orders[ro]["status"] == "done" or news["why"] == "no_answer":
            continue
        r = next(p for p in orders[ro]["parts"] if p["part_id"] == part)["request"]
        later = news["arrives_min"] if news["why"] == "new_time" and news["arrives_min"] is not None and news["arrives_min"] >= now else None
        out.append((0, f"late:{ro}:{part}:{r['request_id']}:{r['revision']}", lambda c, ro=ro, part=part, r=r, later=later, why=news["why"]: stalls.replan_late(
            c, ro, part, r["request_id"], r["revision"], arrives_min=later, cannot_supply=why == "cannot_supply")))
    reviews = repo.shortage_reviews(conn)
    dismissed = {(r["ro_id"], r["part_id"]) for r in conn.execute("SELECT ro_id, part_id FROM proposals WHERE status = 'dismissed'")}
    reported = repo.reported_shortages(conn)
    for f in precheck.run(conn)["flagged"]:
        key = (f["ro_id"], f["part_id"])
        if f["fix"] or key in dismissed or reviews.get(key) == "":  # a fix exists, the manager set it aside, or the parts counter has it
            continue
        rank = 1 if key in reported else 2 if f["start_min"] < now else 3 if f["start_min"] - now <= SOON_MIN else 4
        out.append((rank, f"plan:{f['ro_id']}:{f['part_id']}", lambda c, key=key: stalls.propose(c, *key)))
    return [(k, fn) for _, k, fn in sorted(out, key=lambda x: x[0])]


def step(conn):
    """Do the one most pressing thing there is to do, if the manager lets it (rules 1 to 6). Returns whether the day changed.
    Does not commit."""
    lvl = level(conn)
    if lvl == "off":
        return False
    wrote = False
    for n in conn.execute("SELECT * FROM notices WHERE kind = ? AND written_by = 'over' AND closed_because IS NULL ORDER BY id",
                          (notices.FLAG,)).fetchall():
        key = f"over:{n['id']}"
        if not _handled(conn, key):
            _mark(conn, key)
            ran_over(conn, n)
            return True
    day = repo.day(conn)
    open_id = day["open_proposal_id"]
    if open_id:
        p = stalls.get(conn, open_id)
        fresh = day["now_min"] - p["now_min"] <= stalls.PLAN_FRESH_MIN and stalls.still_ahead(p["options"][0], p["ro_id"], day["now_min"])
        if fresh:
            return False  # one decision at a time: it waits with the service manager (spec 118 rule 1)
        conn.execute("UPDATE proposals SET status = 'replaced' WHERE public_id = ?", (open_id,))  # out of date: drawn up again below
        db.set_meta(conn, "agent_redraw", db.get_meta(conn, "agent_redraw", 0) + 1, commit=False)
        wrote = True
    left = left_alone(conn)
    if lvl == "act":
        check = precheck.run(conn)
        if any(f["fix"] and not f["fix"]["over_limit"] and (f["ro_id"], f["part_id"]) not in left for f in check["flagged"]):
            before = _snapshot(conn)
            placed = precheck.order_fixes(conn, NAME, skip=left)
            if placed:
                what = (f"Ordered the {_lower(placed[0]['part'])} for {placed[0]['ro_id']} from {placed[0]['source']}, ${placed[0]['cost']:.0f}."
                        if len(placed) == 1 else f"Ordered {len(placed)} parts ahead, ${sum(p['cost'] for p in placed):.0f} in all.")
                _record(conn, before, what, [[p["ro_id"], p["part_id"]] for p in placed])
                return True
    tries = f"{db.get_meta(conn, 'plan_version', 1)}.{db.get_meta(conn, 'agent_redraw', 0)}"
    for key, plan_it in _incidents(conn):
        ro, part = key.split(":")[1:3]
        tried = f"{key}@{tries}"
        if (ro, part) in left or _handled(conn, tried):
            continue
        _mark(conn, tried)
        wrote = True
        before = _snapshot(conn)
        try:
            p = plan_it(conn)
        except stalls.StallError:
            continue
        payload = json.loads(conn.execute("SELECT payload FROM proposals WHERE public_id = ?", (p["id"],)).fetchone()["payload"])
        payload.update(prepared_by=NAME, spotted_min=db.get_meta(conn, "now_min", 0))
        conn.execute("UPDATE proposals SET payload = ? WHERE public_id = ?", (json.dumps(payload), p["id"]))
        if lvl == "act" and not _decision_needed(conn, p):
            opt = p["options"][0]
            stalls.approve(conn, p["id"], opt["key"], p["plan_version"], p["ro_id"], NAME, decided_by="agent")
            _record(conn, before, f"Ordered the {_lower(p['part_name'])} for {p['ro_id']} from {opt['source_name']}, "
                                  f"due {clock(opt['arrives_min'])}, ${opt['cost']:.0f}. Nothing else changes.", [[ro, part]])
        return True
    return wrote


def _lower(name):
    return name[:1].lower() + name[1:]
