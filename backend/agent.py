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


def level(conn):
    return db.get_meta(conn, "autonomy", "act")


def set_level(conn, value):
    if value not in LEVELS:
        raise ValueError(value)
    db.set_meta(conn, "autonomy", value, commit=False)


def _snapshot(conn, ro=None):
    """Where the log stands before an action, and, for a plan, how its job stood: what an undo puts back (rule 7)."""
    jobs = {}
    if ro is not None:
        a = conn.execute("SELECT * FROM assignments WHERE ro_id = ?", (ro,)).fetchone()
        jobs[ro] = {"assignment": dict(a) if a else None,
                    "segments": [dict(r) for r in conn.execute("SELECT * FROM segments WHERE ro_id = ?", (ro,))],
                    "reported": [dict(r) for r in conn.execute("SELECT * FROM reported_shortages WHERE ro_id = ?", (ro,))]}
    return {"log": conn.execute("SELECT COALESCE(MAX(id), 0) FROM audit_log").fetchone()[0], "jobs": jobs}


def _record(conn, before, what, keys):
    """Keep what an action did, so it can be undone (rule 7): the orders it placed, its log lines, how its job stood. Does not commit."""
    log_to = conn.execute("SELECT COALESCE(MAX(id), 0) FROM audit_log").fetchone()[0]
    placed = {f"{ro}:{part}": conn.execute("SELECT request_id FROM sourced WHERE ro_id = ? AND part_id = ?", (ro, part)).fetchone()["request_id"]
              for ro, part in keys}
    done = {"log_from": before["log"], "log_to": log_to, "keys": keys, "placed": placed, "jobs": before["jobs"]}
    conn.execute("INSERT INTO agent_actions (at_min, log_id, what, before, plan_version) VALUES (?, ?, ?, ?, ?)",
                 (db.get_meta(conn, "now_min", 0), log_to, what, json.dumps(done), db.get_meta(conn, "plan_version", 1)))


def _still_as_placed(conn, done):
    """Whether every order the action placed is still the live one for its part, and not in yet."""
    for key, request_id in done["placed"].items():
        ro, part = key.split(":")
        row = conn.execute("SELECT request_id, state FROM sourced WHERE ro_id = ? AND part_id = ?", (ro, part)).fetchone()
        if row is None or row["request_id"] != request_id or row["state"] == "received":
            return False
    return True


def undoable(conn):
    """The actions that can still be undone, newest first: within the window, with their orders as they were placed."""
    now = db.get_meta(conn, "now_min", 0)
    return [{"id": r["id"], "at_min": r["at_min"], "what": r["what"]} for r in conn.execute(
        "SELECT * FROM agent_actions WHERE undone_min IS NULL AND at_min >= ? ORDER BY id DESC", (now - UNDO_MIN,))
        if _still_as_placed(conn, json.loads(r["before"]))]


def left_alone(conn):
    """The parts the service manager took back from StallBreaker by undoing what it did: it does not act on them again today."""
    return {tuple(k) for k in db.get_meta(conn, "agent_left", [])}


def undo(conn, action_id, by):
    """Take back what StallBreaker did on its own (rule 7): cancel the orders it placed, put its job back as it stood, and remove
    what it asked of people and its log lines. Nothing else in the day is touched. Raises ValueError when it cannot be. Does not commit."""
    row = conn.execute("SELECT * FROM agent_actions WHERE id = ?", (action_id,)).fetchone()
    now = db.get_meta(conn, "now_min", 0)
    if row is None or row["undone_min"] is not None:
        raise ValueError("That has already been undone, or there is no such action.")
    done = json.loads(row["before"])
    if now - row["at_min"] > UNDO_MIN:
        raise ValueError(f"It can be undone for {UNDO_MIN} minutes after it was done. Plan it again instead.")
    if not _still_as_placed(conn, done):
        raise ValueError("Its order has changed since, or the part is already here. Plan it again instead.")
    for ro, part in done["keys"]:
        qty = conn.execute("SELECT qty FROM ro_parts WHERE ro_id = ? AND part_id = ?", (ro, part)).fetchone()["qty"]
        claims.cancel(conn, ro, part, qty)  # a lending store gets its part back on the count
    for ro, job in done["jobs"].items():
        a = job["assignment"]
        if a:
            conn.execute("UPDATE assignments SET start_min = ?, end_min = ?, tech_id = ?, bay_id = ? WHERE ro_id = ?",
                         (a["start_min"], a["end_min"], a["tech_id"], a["bay_id"], ro))
        conn.execute("DELETE FROM segments WHERE ro_id = ?", (ro,))
        for r in job["segments"]:
            conn.execute("INSERT INTO segments (ro_id, kind, start_min, end_min, tech_id, bay_id) VALUES (?, ?, ?, ?, ?, ?)",
                         (r["ro_id"], r["kind"], r["start_min"], r["end_min"], r["tech_id"], r["bay_id"]))
        conn.execute("DELETE FROM reported_shortages WHERE ro_id = ?", (ro,))
        for r in job["reported"]:
            conn.execute("INSERT INTO reported_shortages (ro_id, part_id, review_reason) VALUES (?, ?, ?)", (r["ro_id"], r["part_id"], r["review_reason"]))
    span = (done["log_from"], done["log_to"])
    conn.execute("DELETE FROM notices WHERE log_id > ? AND log_id <= ?", span)  # what it asked of people
    conn.execute("DELETE FROM audit_log WHERE id > ? AND id <= ?", span)  # its log lines go, so nothing reads it as done
    conn.execute("UPDATE agent_actions SET undone_min = ? WHERE id = ?", (now, action_id))
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'agent_undone', ?)",
                 (now, json.dumps({"what": row["what"], "by": by})))
    left = sorted(left_alone(conn) | {tuple(k) for k in done["keys"]})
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
    """Whether a person must choose (rule 5): the recommended plan trades something off, or it answers a source's news."""
    return p.get("kind") == "late_part" or bool(p["options"][0].get("needs_you"))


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
        before = _snapshot(conn, ro)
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
