"""The stall flow: a part is missing (or running late), the engine proposes plans, a manager approves one."""
import json
import os
import sys
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shopcore import Assign, Plan, Seg, Source, Stall, _stall_in_progress, hold_or_roll_out, metrics, replan, right_shift, validate  # noqa: E402

from . import claims, db, llm, notices, policy, repo, sourcing, words  # noqa: E402

OPTIONS = [
    ("keep_promises", "Fewest missed promises", ("late", "tard", "cost", "moves", "shift", "hold")),
    ("fewest_moves", "Fewest jobs moved", ("moves", "late", "tard", "cost", "shift", "hold")),
]
SOLVE_SECONDS = 4.0
PLAN_FRESH_MIN = 15  # a plan can be approved this long after it was made on the shop's clock (spec 154 rule 6)
VENDOR_REFUSAL = "The local vendor cannot supply the part."
MARGIN_STEP, MARGIN_STEPS = 15, 16  # the lateness margin is searched in 15-minute steps, up to 4 hours


class StallError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _by(name):
    """Who did it, for the log (spec 138 rule 10). Nothing is added when nobody is named."""
    return {"by": name} if name else {}


def _as_dict(a):
    return {"start_min": a.start, "end_min": a.end, "technician": a.tech, "bay": a.bay}


def _late_margin(shop, jobs, live, prev, now, stall, pinned, blocks, source_id, missed, bay):
    """How late can the part be before the day costs another promise? Found by re-planning with a
    later arrival, in 15-minute steps. A later arrival can only make the best plan worse, so a
    binary search is enough."""
    src = next(s for s in stall.sources if s.id == source_id)

    def still_fine(steps):
        later = replace(src, eta=src.eta + steps * MARGIN_STEP)
        one = replace(stall, sources=(later,))
        p = hold_or_roll_out(shop, jobs, prev, now, one, force_source=later.id, order=("late",), bay=bay, time_limit=1.5, pinned=pinned, blocks=blocks, deterministic=True)
        return p is not None and metrics(jobs, p, live, now, one)["late"] <= missed

    if still_fine(MARGIN_STEPS):
        return MARGIN_STEPS * MARGIN_STEP
    ok, bad = 0, MARGIN_STEPS
    while bad - ok > 1:
        mid = (ok + bad) // 2
        if still_fine(mid):
            ok = mid
        else:
            bad = mid
    return ok * MARGIN_STEP


def _outcome_of(option):
    return {k: option[k] for k in ("missed_promises", "late_minutes", "jobs_moved", "bay_blocked_min", "cost", "arrives_min", "proven_best", "late_margin_min", "late_margin_capped")}


def _why_not(source, outcome, best):
    """One sentence on why the engine did not choose this source: the first goal it loses on,
    in the engine's own goal order."""
    if not source["safe"]:
        return f"Risky to lend: {source['risk_basis']}."
    more = outcome["missed_promises"] - best["missed_promises"]
    if more > 0:
        return f"{more} more promise{'s' if more > 1 else ''} missed."
    more = outcome["late_minutes"] - best["late_minutes"]
    if more > 0:
        return f"No more promises missed, but {more} more late minutes."
    more = outcome["cost"] - best["cost"]
    if more > 0:
        return f"Keeps the same promises, but costs ${more:.0f} more."
    more = outcome["jobs_moved"] - best["jobs_moved"]
    if more > 0:
        return f"Same promises and cost, but moves {more} more job{'s' if more > 1 else ''}."
    return "As good as the chosen source."


def _explain_sources(conn, shop, jobs, live, prev, now, stall, pinned, blocks, cands, options, forced, bay="auto"):
    """For every source that has the part: what the day would look like with it, and, if the engine
    did not choose it, why not. Each outcome is a real re-plan with that source forced."""
    outcomes = {options[0]["source_id"]: _outcome_of(options[0])}
    for src in stall.sources:
        if src.id not in outcomes:
            what_if = _solve(conn, shop, jobs, live, prev, now, stall, pinned, blocks, src.id, only=OPTIONS[:1], bay=bay)
            outcomes[src.id] = _outcome_of(what_if[0])
    if forced:
        free = hold_or_roll_out(shop, jobs, prev, now, stall, order=OPTIONS[0][2], bay=bay, time_limit=SOLVE_SECONDS, pinned=pinned, blocks=blocks, deterministic=True)
        engine_pick = free.source.id if free else forced
    else:
        engine_pick = options[0]["source_id"]
    best = outcomes[engine_pick]
    for c in cands:
        o = outcomes.get(c["id"])
        c["outcome"] = o
        c["why_not"] = None if o is None or c["id"] == engine_pick else _why_not(c, o, best)
    return engine_pick


def _worse_by(other, chosen):
    """How the other way of handling the bay is worse, in the engine's goal order. 'other' uses the engine's names."""
    for theirs, ours, text in (("late", "missed_promises", "{n} more promise{s} missed"), ("tard", "late_minutes", "{n} more late minutes"),
                               ("cost", "cost", "${n:.0f} more in sourcing"), ("moved", "jobs_moved", "{n} more job{s} moved")):
        more = other[theirs] - chosen[ours]
        if more > 0:
            return text.format(n=more, s="s" if more != 1 else "")
    return None


def _bay_note(p, job, cur, option, chosen_by_manager=False):
    """One sentence on what happens to the bay, and why."""
    why = p.info.get("bay_why")
    if why == "not_started":
        return None
    if chosen_by_manager and p.info["bay"] == "roll_out":
        return (f"You chose to roll the car out. It takes {cur.tech} {job.roll_out} min and frees {cur.bay} from "
                f"{repo.clock(p.info['rolled_out_until'])}; setting the car up again later adds {job.set_up} min.")
    if chosen_by_manager:
        return f"You chose to keep the car in {cur.bay} until the work is done."
    if why == "cannot_move":
        return f"This car cannot be moved while it is apart, so {cur.bay} stays blocked until the work is done."
    if p.info["bay"] == "roll_out":
        note = f"Rolling the car out takes {cur.tech} {job.roll_out} min and frees {cur.bay} from {repo.clock(p.info['rolled_out_until'])}."
        worse = _worse_by(p.info["other"], option) if p.info.get("other") else None
        return note + (f" Keeping it in the bay would mean {worse}." if worse else "")
    return (f"The car could be rolled out ({job.roll_out} min of work, {job.set_up} min to set up again), "
            f"but that would keep no more promises and save no waiting, so it stays in {cur.bay}.")


def _solve(conn, shop, jobs, live, prev, now, stall, pinned, blocks, force_source=None, only=None, margins=True, bay="auto", bay_chosen_by_manager=False):
    """Ask the engine for each kind of plan. 'live' is the plan on the board, used to list what would move;
    'prev' is what the engine re-plans from (the same, except when a waiting job is being re-timed)."""
    ro_id = stall.job
    dismantled = _stall_in_progress(prev, now, stall)  # if not, the stalled job is just one more job that may move
    safe = {s.id: s.safe for s in stall.sources}
    info = {r["id"]: r for r in conn.execute("SELECT id, vehicle, promise_min FROM repair_orders")}
    options = []
    for key, title, goal_order in (only or OPTIONS):
        p = hold_or_roll_out(shop, jobs, prev, now, stall, force_source=force_source, order=goal_order, bay=bay,
                             time_limit=SOLVE_SECONDS, pinned=pinned, blocks=blocks, deterministic=True)
        if p is None:
            continue
        validate(shop, jobs, p, now, prev, stall, pinned, blocks)
        m = metrics(jobs, p, live, now, stall)
        changes = [{"ro_id": j.id, "description": j.desc, "before": _as_dict(live.assign[j.id]), "after": _as_dict(p.assign[j.id])}
                   for j in jobs if not (dismantled and j.id == ro_id) and live.assign[j.id].start >= now and p.assign[j.id] != live.assign[j.id]]
        late = [{"ro_id": j.id, "vehicle": info[j.id]["vehicle"], "description": j.desc, "promise_min": j.due, "end_min": p.assign[j.id].end,
                 "late_before": live.assign[j.id].end > j.due} for j in jobs if p.assign[j.id].end > j.due]
        options.append({
            "key": key, "title": title, "source_id": p.source.id, "source_name": p.source.name,
            "arrives_min": now + p.source.eta, "cost": p.source.cost,
            "missed_promises": m["late"], "late_minutes": m["tard"], "jobs_moved": len(changes), "bay_blocked_min": p.hold,
            "proven_best": p.info["proven"], "solve_seconds": round(p.info["seconds"], 3),
            "stalled_job": _as_dict(p.assign[ro_id]), "changes": changes, "late_orders": late,
            "bay_decision": p.info.get("bay"), "rolled_out_until": p.info.get("rolled_out_until"),
            "assignments": {jid: _as_dict(a) for jid, a in p.assign.items()},
        })
        stalled_job = next(j for j in jobs if j.id == ro_id)
        explain = bay == "auto" or bay_chosen_by_manager
        options[-1]["bay_note"] = _bay_note(p, stalled_job, live.assign[ro_id], options[-1], bay_chosen_by_manager) if explain else None
    if not options:
        raise StallError(409, "The engine could not find a workable plan.")
    # A second card is worth showing only if it differs in something the manager can see.
    shown = lambda o: (o["source_id"], o["missed_promises"], o["late_minutes"], o["jobs_moved"], o["bay_blocked_min"], o["bay_decision"])
    if len(options) == 2 and shown(options[0]) == shown(options[1]):
        options = [dict(options[0], title="Recommended plan")]
    for o in options:
        o["needs_you"] = policy.needs_a_person(o, safe[o["source_id"]])
    if margins:
        for o in options:
            o["late_margin_min"] = _late_margin(shop, jobs, live, prev, now, stall, pinned, blocks, o["source_id"], o["missed_promises"],
                                                o["bay_decision"] or "hold")
            o["late_margin_capped"] = o["late_margin_min"] == MARGIN_STEPS * MARGIN_STEP
    return options


def _no_replan(shop, jobs, prev, now, stall, source, pinned, in_progress):
    """What happens if nobody re-plans and the shop simply waits for the part."""
    if in_progress:
        base = right_shift(shop, jobs, prev, now, stall, source, pinned)
    else:
        waiting = [replace(j, release=max(j.release, now + source.eta)) if j.id == stall.job else j for j in jobs]
        base = right_shift(shop, waiting, prev, now, pinned=pinned)
    bm = metrics(jobs, base)
    return {"source_id": source.id, "source_name": source.name, "arrives_min": now + source.eta, "cost": source.cost,
            "missed_promises": bm["late"], "late_minutes": bm["tard"], "bay_blocked_min": base.hold}


def _add_same_source_wait(options, shop, jobs, prev, now, stall, pinned, in_progress):
    sources = {source.id: source for source in stall.sources}
    for option in options:
        option["same_source_wait"] = _no_replan(
            shop, jobs, prev, now, stall, sources[option["source_id"]], pinned, in_progress,
        )


def _store(conn, now, payload, *, commit=True):
    covered = (payload["ro_id"], payload["part_id"])
    pending = repo.parts_blocked(conn) - {covered}
    for option in payload["options"]:
        unresolved = set(repo.peg(conn, now, option["assignments"], covered)) | pending
        option["unresolved_parts"] = [
            {"ro_id": ro_id, "part_id": part_id}
            for ro_id, part_id in sorted(unresolved)
        ]
    version = db.get_meta(conn, "plan_version", 1)
    # A plan drafted on an older version can never be approved, so it no longer holds the queue.
    conn.execute("UPDATE proposals SET status = 'replaced' WHERE status = 'open' AND plan_version != ?", (version,))
    waiting = conn.execute("SELECT ro_id, payload FROM proposals WHERE status = 'open' AND NOT (ro_id = ? AND part_id = ?)",
                           (payload["ro_id"], payload["part_id"])).fetchone()
    if waiting is not None:  # spec 118 rule 1: never replace another repair's stall silently
        name = json.loads(waiting["payload"])["part_name"].lower()
        conn.rollback()
        raise StallError(409, f"{waiting['ro_id']}'s {name} is waiting for the service manager's decision. Report this one after that.")
    conn.execute("UPDATE proposals SET status = 'replaced' WHERE status = 'open'")
    proposal_id = uuid4().hex
    conn.execute("INSERT INTO proposals (public_id, created_min, plan_version, ro_id, part_id, status, payload) VALUES (?, ?, ?, ?, ?, 'open', ?)",
                 (proposal_id, now, version, payload["ro_id"], payload["part_id"], json.dumps(payload)))
    if payload["kind"] == "late_part":
        _keep_said(conn, now, payload)
    if commit:
        conn.commit()
    return get(conn, proposal_id)


def _keep_said(conn, now, payload):
    """What the source said is a fact of its own: it stays until the service manager decides or the part is here,
    whatever becomes of the plans drawn up for it (spec 147 rule 1). Planning it again without news keeps the news already held."""
    key, request_id = (payload["ro_id"], payload["part_id"]), payload["request"]["request_id"]
    held = conn.execute("SELECT * FROM source_said WHERE ro_id = ? AND part_id = ?", key).fetchone()
    if held is not None and held["request_id"] == request_id and payload["why"] == "no_answer":
        return
    conn.execute("INSERT OR REPLACE INTO source_said (ro_id, part_id, request_id, why, arrives_min, at_min) VALUES (?, ?, ?, ?, ?, ?)",
                 (*key, request_id, payload["why"], payload.get("new_arrives_min"), now))


def _forget_said(conn, ro_id, part_id):
    conn.execute("DELETE FROM source_said WHERE ro_id = ? AND part_id = ?", (ro_id, part_id))


def record_shortage(conn, ro_id, part_id, by=None, *, parts_first=False):
    """Save an observed shortage independently of any draft. Return whether it was new. `by` is the name of the person reporting it."""
    pair = (ro_id, part_id)
    if conn.execute("SELECT 1 FROM reported_shortages WHERE ro_id = ? AND part_id = ?", pair).fetchone():
        return False
    if not conn.execute("SELECT 1 FROM repair_orders WHERE id = ?", (ro_id,)).fetchone():
        raise StallError(404, f"There is no repair order {ro_id}.")
    need = conn.execute("""
        SELECT a.end_min, s.state FROM ro_parts p
        JOIN assignments a ON a.ro_id = p.ro_id
        LEFT JOIN sourced s ON s.ro_id = p.ro_id AND s.part_id = p.part_id
        WHERE p.ro_id = ? AND p.part_id = ?
    """, pair).fetchone()
    if need is None:
        raise StallError(409, f"{ro_id} has no scheduled work using {part_id}.")
    now = db.get_meta(conn, "now_min", 0)
    # A job past its planned end that never had this part is still to do (spec 152 rule 1), so it can be reported (spec 153 rule 1).
    if need["end_min"] <= now and pair not in repo.peg(conn, now) and not any(rid == ro_id for rid, _ in repo.parts_blocked(conn)):
        raise StallError(409, f"{ro_id} is already finished.")
    if need["state"] == "received":
        raise StallError(409, f"{part_id} has already been received for {ro_id}.")
    with conn:
        inserted = conn.execute("""
            INSERT INTO reported_shortages (ro_id, part_id, review_reason) VALUES (?, ?, ?)
            ON CONFLICT (ro_id, part_id) DO NOTHING
        """, (*pair, "" if parts_first else None))
        if inserted.rowcount == 1:  # the day's log keeps the report, with whose job it is (spec 134 rule 7)
            told = conn.execute("""SELECT a.tech_id, COALESCE(p.name, ?) AS part FROM assignments a
                                   LEFT JOIN parts p ON p.id = ? WHERE a.ro_id = ?""", (part_id, part_id, ro_id)).fetchone()
            conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'shortage_reported', ?)",
                         (db.get_meta(conn, "now_min", 0), json.dumps({"ro_id": ro_id, "part": told["part"], "technician": told["tech_id"], **_by(by)})))
    return inserted.rowcount == 1


def propose(conn, ro_id, part_id, force_source=None, force_bay=None, *, parts_quote=None):
    """A part is missing. Work out the sources and plan options, store them, and return them."""
    parts_review = parts_quote is not None
    now = db.get_meta(conn, "now_min", 0)
    order = conn.execute("SELECT * FROM repair_orders WHERE id = ?", (ro_id,)).fetchone()
    if order is None:
        raise StallError(404, f"There is no repair order {ro_id}.")
    need = conn.execute("SELECT qty FROM ro_parts WHERE ro_id = ? AND part_id = ?", (ro_id, part_id)).fetchone()
    part = conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone()
    if need is None or part is None:
        raise StallError(409, f"{ro_id} does not use part {part_id}.")
    shop, jobs, plan, pinned, blocks = repo.load_engine(conn, replacing=(ro_id, part_id))
    # A job its technician started is pinned only to keep it where it is. Once a part of it is missing it is
    # planned like any job under way, whoever says so first (spec 153 rule 2).
    if ro_id in pinned and not conn.execute("SELECT 1 FROM segments WHERE ro_id = ? AND kind = 'hold'", (ro_id,)).fetchone():
        pinned = pinned - {ro_id}
    waiting = ro_id in pinned
    current = plan.assign[ro_id]
    reported = (ro_id, part_id) in repo.reported_shortages(conn)
    if current.end <= now and not (waiting or reported or (ro_id, part_id) in repo.peg(conn, now)):
        raise StallError(409, f"{ro_id} is already finished.")
    ordered = conn.execute("SELECT state FROM sourced WHERE ro_id = ? AND part_id = ?", (ro_id, part_id)).fetchone()
    in_progress = waiting or (not ordered and current.start < now < current.end)
    if ordered and ordered["state"] == "received":
        raise StallError(409, f"{part['name']} has already been received for {ro_id}.")
    if ordered and (waiting or current.start >= now) and not reported:
        raise StallError(409, f"{part['name']} is already on its way for {ro_id}.")

    review = repo.shortage_reviews(conn).get((ro_id, part_id))
    if review == "" and not parts_review:
        raise StallError(409, "The parts counter is checking the local vendor for this shortage.")
    cands = sourcing.candidates(conn, part_id, need["qty"])
    for candidate in cands:
        if candidate["id"] == "vendor":
            if review == VENDOR_REFUSAL:
                candidate["available"] = False
            if parts_review:
                candidate["cost"], candidate["eta_min"] = parts_quote
    usable = [c for c in cands if c["available"]]
    if force_source and force_source not in {c["id"] for c in usable}:
        raise StallError(422, "That source does not have the part.")
    sources = tuple(Source(c["id"], c["name"], c["eta_min"], c["cost"], c["risk"] or 0.0, c["safe"]) for c in usable)
    if force_bay == "roll_out" and (waiting or not in_progress or next(j for j in jobs if j.id == ro_id).roll_out is None):
        raise StallError(422, "This car cannot be rolled out." if in_progress else "This car has not been taken apart, so there is nothing to roll out.")
    prev, pins, blks, done = _resume_context(conn, ro_id, now, plan, pinned, blocks, restart=not in_progress and current.start < now)
    stall = Stall(ro_id, part["name"], sources, done)
    bay = "hold" if waiting or (parts_review and in_progress) else force_bay if in_progress and force_bay else "auto"
    options = _solve(conn, shop, jobs, plan, prev, now, stall, pins, blks, force_source,
                     only=OPTIONS[:1] if parts_review else None, margins=not parts_review,
                     bay=bay, bay_chosen_by_manager=bay != "auto")
    if parts_review:
        option = options[0]
        for job in jobs:
            before = plan.assign[job.id]
            after = option["assignments"][job.id]
            if job.id == ro_id and in_progress:
                if (after["technician"] != current.tech or after["bay"] != current.bay
                        or after["end_min"] > min(job.due, policy.CLOSING_MIN)):
                    return None
            elif after != _as_dict(before):
                return None
        if option["needs_you"]:
            return None
        return {"kind": "missing_part", "ro_id": ro_id, "part_id": part_id, "part_name": part["name"],
                "qty": need["qty"], "now_min": now, "in_progress": in_progress, "retiming_hold": waiting,
                "current": _as_dict(current), "options": options, "description": order["description"],
                "no_replan": _no_replan(shop, jobs, prev, now, stall, next(src for src in sources if src.id == force_source), pins, in_progress)}
    cheapest = min((s for s in sources if s.safe), key=lambda s: (s.cost, s.eta))
    engine_pick = _explain_sources(conn, shop, jobs, plan, prev, now, stall, pins, blks, cands, options, force_source, bay)
    _add_way_back(conn, options, part_id, need["qty"], now)
    _add_same_source_wait(options, shop, jobs, prev, now, stall, pins, in_progress)
    conn.execute("INSERT OR IGNORE INTO reported_shortages (ro_id, part_id) VALUES (?, ?)", (ro_id, part_id))
    # When somebody reported it, if anybody did: a plan made ahead of a report does not say it was reported (spec 147 rule 6).
    told = next((r["at_min"] for r in conn.execute("SELECT at_min, detail FROM audit_log WHERE kind = 'shortage_reported' ORDER BY id DESC")
                 if (lambda d: d.get("ro_id") == ro_id and d.get("part") == part["name"])(json.loads(r["detail"]))), None)
    return _store(conn, now, {
        "retiming_hold": waiting, "reported_min": told,
        "engine_source_id": engine_pick,
        "kind": "missing_part", "ro_id": ro_id, "vehicle": order["vehicle"], "description": order["description"], "promise_min": order["promise_min"],
        "part_id": part_id, "part_name": part["name"], "qty": need["qty"], "now_min": now, "in_progress": in_progress,
        "forced_source": force_source, "forced_bay": force_bay if bay != "auto" else None,
        "can_roll_out": not waiting and in_progress and next(j for j in jobs if j.id == ro_id).roll_out is not None,
        "current": _as_dict(current), "sources": cands, "options": options,
        "no_replan": _no_replan(shop, jobs, prev, now, stall, cheapest, pins, in_progress),
    })


def review_shortage(conn, ro_id, part_id, answer, by, *, cost=None, lead_minutes=None):
    """Check the vendor quote against the live day, or leave the shortage with the manager."""
    key = (ro_id, part_id)
    report = conn.execute("SELECT review_reason FROM reported_shortages WHERE ro_id = ? AND part_id = ?", key).fetchone()
    if report is None or report["review_reason"] != "":
        raise StallError(409, "This shortage is no longer waiting for the parts counter.")
    vendor = sourcing.primary_vendor(conn)
    if vendor is not None:
        cost = vendor["surcharge"] if cost is None else cost
        lead_minutes = vendor["lead_minutes"] if lead_minutes is None else lead_minutes
    if answer == "cannot_supply":
        reason = VENDOR_REFUSAL
    elif answer == "different_quote":
        reason = "The parts counter passed it on."
    elif vendor is None:
        reason = "There is no local vendor configured."
    elif cost > policy.SPEND_LIMIT:
        reason = f"The local vendor costs more than the ${policy.SPEND_LIMIT} spending limit."
    elif conn.execute("SELECT 1 FROM sourced WHERE ro_id = ? AND part_id = ?", key).fetchone():
        reason = "The part already has a supplier request that needs review."
    else:
        if repo.day(conn)["open_proposal_id"]:
            raise StallError(409, "Finish the open plan before confirming this order.")
        try:
            plan = propose(conn, *key, force_source=vendor["id"], parts_quote=(cost, lead_minutes))
        except StallError as error:
            if error.status != 409:
                raise
            plan = None
        if plan:
            saved = _store(conn, plan["now_min"], plan, commit=False)
            approve(conn, saved["id"], plan["options"][0]["key"], saved["plan_version"], ro_id, by, decided_by="parts")
            return {"ordered": True}
        reason = "The vendor delivery would require a schedule change or risk a customer promise."
    conn.execute("UPDATE reported_shortages SET review_reason = ? WHERE ro_id = ? AND part_id = ?", (reason, *key))
    return {"ordered": False, "reason": reason}


def _add_way_back(conn, options, part_id, qty, now, moved_from=None):
    """Each plan says when its part is needed, which other source could step in, and until when (spec 113)."""
    for o in options:
        o.update(claims.way_back(conn, part_id, qty, o["source_id"], o["stalled_job"]["start_min"], now, moved_from))


def _resume_context(conn, ro_id, now, plan, pinned, blocks, restart=False):
    # An overdue forecast for an unstarted repair is not work already performed.
    overdue = {rid for rid, _ in repo.parts_blocked(conn) if rid != ro_id and rid not in pinned and plan.assign[rid].start < now}
    assign = {rid: a for rid, a in plan.assign.items() if rid not in overdue}
    pins, blks, done = pinned, blocks, None
    if ro_id in pinned:
        # Re-time the waiting job: treat the rest of its work as in progress from now, in the same bay.
        row = conn.execute("SELECT * FROM segments WHERE ro_id = ? AND kind = 'done' ORDER BY id DESC", (ro_id,)).fetchone()
        done = Seg(ro_id, row["start_min"], row["end_min"], row["tech_id"], row["bay_id"], "done")
        current = plan.assign[ro_id]
        rest = current.end - current.start
        assign[ro_id] = Assign(min(done.start, now - 1), now + rest, current.tech, current.bay)
        pins = pinned - {ro_id}
        blks = ()  # everything other cars are holding stays blocked: bays waiting for a part, and a car still being rolled out
        for r in conn.execute("SELECT * FROM segments WHERE ro_id != ?", (ro_id,)):
            blks += ((r["bay_id"], r["start_min"], r["end_min"]),) + (((r["tech_id"], r["start_min"], r["end_min"]),) if r["kind"] == "done" else ())
    elif restart:
        assign.pop(ro_id)
    return Plan(assign=assign), pins, blks, done


def _supplier_request(conn, ro_id, part_id, request_id):
    src = conn.execute("SELECT * FROM sourced WHERE ro_id = ? AND part_id = ?", (ro_id, part_id)).fetchone()
    if src is None or src["request_id"] != request_id:
        raise StallError(409, "That supplier request has changed. Refresh the job before recording a reply.")
    return src


def _check_request_revision(src, revision):
    if src["state"] == "received" or src["revision"] != revision:
        raise StallError(409, "That supplier request has changed or the part is already here. Refresh the job.")


def _on_its_way(conn, ro_id, part_id, request_id, revision):
    """The state of a part that has been ordered, as the engine needs it to plan around a change."""
    now = db.get_meta(conn, "now_min", 0)
    src = _supplier_request(conn, ro_id, part_id, request_id)
    _check_request_revision(src, revision)
    shop, jobs, plan, pinned, blocks = repo.load_engine(conn, replacing=(ro_id, part_id))
    current = plan.assign[ro_id]
    waiting = ro_id in pinned  # the car is dismantled and its bay is blocked
    prev, pins, blks, done = _resume_context(conn, ro_id, now, plan, pinned, blocks, restart=current.start < now)
    return SimpleNamespace(
        now=now, src=src, shop=shop, jobs=jobs, plan=plan, prev=prev, pins=pins, blks=blks, current=current, waiting=waiting, done=done,
        order=conn.execute("SELECT * FROM repair_orders WHERE id = ?", (ro_id,)).fetchone(),
        part=conn.execute("SELECT * FROM parts WHERE id = ?", (part_id,)).fetchone(),
        qty=conn.execute("SELECT qty FROM ro_parts WHERE ro_id = ? AND part_id = ?", (ro_id, part_id)).fetchone()["qty"])


def check_late(conn, ro_id, part_id, arrives_min, request_id, revision):
    """A part that is already on its way will arrive at a different time. Does the plan still hold?

    If the job was not due to (re)start before the new arrival, nothing has to change. If it was,
    the answer says what staying with this source would cost. Nothing is saved, so a slider can ask
    as often as it likes; replan_late saves the new plans as a proposal."""
    st = _on_its_way(conn, ro_id, part_id, request_id, revision)
    if arrives_min < st.now:
        raise StallError(422, "The new arrival time cannot be in the past.")
    if arrives_min <= st.current.start:
        return {"holds": True, "starts_min": st.current.start, "spare_min": st.current.start - arrives_min, "arrives_min": arrives_min}
    stall = Stall(ro_id, st.part["name"], (Source(st.src["source_id"], st.src["source_name"], arrives_min - st.now, 0, 0.0, True),), st.done)
    best = _solve(conn, st.shop, st.jobs, st.plan, st.prev, st.now, stall, st.pins, st.blks, only=OPTIONS[:1], margins=False, bay="hold")[0]
    return {"holds": False, "arrives_min": arrives_min, "missed_promises": best["missed_promises"],
            "late_minutes": best["late_minutes"], "jobs_moved": best["jobs_moved"]}


def replan_late(conn, ro_id, part_id, request_id, revision, arrives_min=None, cannot_supply=False, force_source=None):
    """The source of a part on its way has slipped, said no, or not answered: plan the day again.

    Every other source that has the part is in the running, timed from now. So is the current
    source: at its new time if it gave one, at its recorded time if that is still ahead, and not at
    all if it cannot supply. The result is saved as a proposal to approve (spec 113)."""
    st = _on_its_way(conn, ro_id, part_id, request_id, revision)
    now, src = st.now, st.src
    if arrives_min is not None:
        if cannot_supply:
            raise StallError(422, "Give a new arrival time, or say the source cannot supply, not both.")
        if arrives_min < now:
            raise StallError(422, "The new arrival time cannot be in the past.")
        if arrives_min <= st.current.start:
            raise StallError(409, "The plan still holds with that arrival time. Record the new time instead.")
    why = "cannot_supply" if cannot_supply else "new_time" if arrives_min is not None else "no_answer"
    stays_at = arrives_min if arrives_min is not None else src["arrives_min"] if not cannot_supply and src["arrives_min"] > now else None
    # The current source is taken from the request itself: the stock table already has this part taken off.
    table = [{"id": src["source_id"], "name": src["source_name"], "kind": "on_its_way", "eta_min": (stays_at or now) - now, "cost": src["cost"],
              "on_hand": None, "available": stays_at is not None, "risk": None, "risk_basis": None, "safe": True}]
    others = [c for c in sourcing.candidates(conn, part_id, st.qty) if c["id"] != src["source_id"]]
    sources = [Source(src["source_id"], src["source_name"], stays_at - now, 0, 0.0, True)] if stays_at is not None else []  # staying costs nothing new
    sources += [Source(c["id"], c["name"], c["eta_min"], c["cost"], c["risk"] or 0.0, c["safe"]) for c in others if c["available"]]
    if force_source and force_source not in {x.id for x in sources}:
        raise StallError(422, "That source is not in the running for this part.")
    stall = Stall(ro_id, st.part["name"], tuple(sources), st.done)
    options = _solve(conn, st.shop, st.jobs, st.plan, st.prev, now, stall, st.pins, st.blks, force_source, bay="hold")  # a car waiting in its bay stays there
    table += others
    engine_pick = _explain_sources(conn, st.shop, st.jobs, st.plan, st.prev, now, stall, st.pins, st.blks, table, options, force_source, "hold")
    _add_way_back(conn, options, part_id, st.qty, now, src["source_id"])
    _add_same_source_wait(options, st.shop, st.jobs, st.prev, now, stall, st.pins, st.waiting)
    waits_for = sources[0] if stays_at is not None else min((x for x in sources if x.safe), key=lambda x: (x.cost, x.eta))
    return _store(conn, now, {
        "kind": "late_part", "why": why, "old_source_id": src["source_id"], "old_source_name": src["source_name"],
        "request": {"request_id": request_id, "revision": revision},
        "ro_id": ro_id, "vehicle": st.order["vehicle"], "description": st.order["description"], "promise_min": st.order["promise_min"],
        "part_id": part_id, "part_name": st.part["name"], "qty": st.qty, "now_min": now, "in_progress": st.waiting,
        "forced_source": force_source, "forced_bay": None, "can_roll_out": False, "current": _as_dict(st.current),
        "old_arrives_min": src["arrives_min"], "new_arrives_min": arrives_min,
        "sources": table, "engine_source_id": engine_pick, "options": options,
        "no_replan": _no_replan(st.shop, st.jobs, st.prev, now, stall, waits_for, st.pins, st.waiting),
    })


def _apply_assignments(conn, assignments):
    conn.executemany("UPDATE assignments SET start_min = ?, end_min = ?, tech_id = ?, bay_id = ? WHERE ro_id = ?",
                     ((a["start_min"], a["end_min"], a["technician"], a["bay"], jid) for jid, a in assignments.items()))


def _schedule_after_receipt(conn, ro_id, now):
    """A part came in after its job was due to start: re-time the job from now. Returns the jobs that moved, as a plan's
    `changes`, and whether the car had been taken apart; nothing when the job did not have to move."""
    if any(rid == ro_id for rid, _ in repo.parts_blocked(conn)):
        return None
    shop, jobs, live, pinned, blocks = repo.load_engine(conn)
    if live.assign[ro_id].start >= now:
        return None
    prev, pins, blks, done = _resume_context(conn, ro_id, now, live, pinned, blocks, restart=True)
    stall = Stall(ro_id, "received part", (Source("received", "Received", 0, 0),), done)
    plan = replan(shop, jobs, prev, now, stall, order=("moves", "tard"), time_limit=SOLVE_SECONDS,
                  pinned=pins, blocks=blks, deterministic=True)
    if plan is None:
        raise StallError(409, "The shop could not find a new slot for this repair after receipt.")
    validate(shop, jobs, plan, now, prev, stall, pins, blks)
    _apply_assignments(conn, {jid: _as_dict(a) for jid, a in plan.assign.items()})
    if done:
        conn.execute("UPDATE segments SET end_min = ? WHERE ro_id = ? AND kind = 'hold'", (plan.assign[ro_id].start, ro_id))
    changes = [{"ro_id": j.id, "description": j.desc, "due": j.due, "before": _as_dict(live.assign[j.id]), "after": _as_dict(plan.assign[j.id])}
               for j in jobs if plan.assign[j.id] != live.assign[j.id] and (j.id == ro_id or live.assign[j.id].start >= now)]
    return changes, bool(done)


def _tell_after_receipt(conn, log_id, now, ro_id, part, moved):
    """The notices a late receipt owes (spec 127 rule 8): the technicians it moved, and customers now later than before."""
    changes, taken_apart = moved
    mine = next((c for c in changes if c["ro_id"] == ro_id), None)
    if mine is None:
        return
    stalled = {"ro_id": ro_id, "description": mine["description"], "part_name": part, "in_progress": taken_apart, "job": mine["after"],
               "note": f" The {part[:1].lower() + part[1:]} came in at {repo.clock(now)}."}
    vehicles = {r["id"]: r["vehicle"] for r in conn.execute("SELECT id, vehicle FROM repair_orders")}
    messages = [{"ro_id": c["ro_id"], "vehicle": vehicles[c["ro_id"]], "written_by": words.FIXED,
                 "text": words.customer_message(vehicles[c["ro_id"]], c["ro_id"], c["due"], c["after"]["end_min"], c["ro_id"] == ro_id)}
                for c in changes if c["after"]["end_min"] > c["due"] and c["after"]["end_min"] > c["before"]["end_min"]]
    notices.after_receipt(conn, log_id, now, changes, stalled, messages)


def answer(conn, ro_id, part_id, what, request_id, revision, by=None):
    """Record what the source said about a part on its way: it confirmed it, or the part has been received."""
    src = _supplier_request(conn, ro_id, part_id, request_id)
    if src["state"] == what and revision <= src["revision"]:
        return False
    _check_request_revision(src, revision)
    now = db.get_meta(conn, "now_min", 0)
    part = conn.execute("SELECT name FROM parts WHERE id = ?", (part_id,)).fetchone()["name"]
    news = claims.said(conn).get((ro_id, part_id))
    if what == "confirmed" and news and news["why"] != "no_answer":
        # The source said something the plan cannot absorb. A later click on "confirmed" must not wipe that (spec 147 rule 2).
        told = "said it cannot supply" if news["why"] == "cannot_supply" else f"now says {repo.clock(news['arrives_min'])} for"
        raise StallError(409, f"{src['source_name']} {told} the {part[:1].lower() + part[1:]} for {ro_id}. That is with the service manager for a new plan.")
    _forget_said(conn, ro_id, part_id)
    conn.execute("UPDATE sourced SET state = ?, revision = revision + 1 WHERE request_id = ?", (what, request_id))
    moved = None
    if what == "received":
        conn.execute("DELETE FROM reported_shortages WHERE ro_id = ? AND part_id = ?", (ro_id, part_id))
        moved = _schedule_after_receipt(conn, ro_id, now)
    conn.execute("UPDATE proposals SET status = 'replaced' WHERE status = 'open' AND ro_id = ? AND part_id = ?", (ro_id, part_id))
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'request_answered', ?)",
                          (now, json.dumps({"ro_id": ro_id, "part": part, "source": src["source_name"], "answer": what, "arrives_min": src["arrives_min"], **_by(by)})))
    if moved:
        _tell_after_receipt(conn, logged.lastrowid, now, ro_id, part, moved)
    elif (what == "received" and not any(rid == ro_id for rid, _ in repo.parts_blocked(conn))
          and conn.execute("SELECT 1 FROM audit_log WHERE kind IN ('stall_resolved', 'part_late_replanned', 'source_switched') AND detail LIKE ?",
                           (f'%"ro_id": "{ro_id}"%',)).fetchone()):  # a part ordered ahead of its job was never a stall: no notice
        notices.part_here(conn, logged.lastrowid, now, ro_id, part)  # the job kept its time: its technician hears the part is in (spec 151)
    if what == "received":  # a confirmation leaves the schedule as it was: plans made before it can still be approved (spec 154 rule 6)
        db.bump_plan_version(conn)
    if what == "received" and not moved:  # in before its job was due: the job may be able to go sooner (spec 146 rule 7)
        conn.execute("INSERT OR REPLACE INTO early_offers (ro_id, part, came_min, plan_version, payload) VALUES (?, ?, ?, 0, '{}')", (ro_id, part, now))
    refresh_early(conn)
    return True


def _plan_moved(conn, ro_id, part):
    """The other jobs moved by the last plan approved for this job's part; None when no plan was approved for it."""
    for row in conn.execute("SELECT detail FROM audit_log WHERE kind IN ('stall_resolved', 'part_late_replanned', 'source_switched') ORDER BY id DESC"):
        d = json.loads(row["detail"])
        if d.get("ro_id") == ro_id and d.get("part") == part:
            return [j for j in d.get("jobs_moved", []) if j != ro_id]
    return None


def _sooner(conn, ro_id, part, now):
    """Where a job could go now that its part is in before the plan expected it (spec 146 rules 7, 8). Returns the jobs
    that would move, as a plan's `changes` with this job first, and whether the car is waiting in its bay. None when the
    job cannot finish sooner."""
    others = _plan_moved(conn, ro_id, part)
    if others is None or any(rid == ro_id for rid, _ in repo.parts_blocked(conn)):
        return None
    shop, jobs, live, pinned, blocks = repo.load_engine(conn)
    cur = live.assign.get(ro_id)
    held = conn.execute("SELECT 1 FROM segments WHERE ro_id = ? AND kind = 'hold' AND end_min > ?", (ro_id, now)).fetchone() is not None
    if cur is None or cur.start <= now or (ro_id in pinned and not held):
        return None
    everyone = frozenset(j.id for j in jobs)

    def solve(free, order):
        prev, blks, stall = Plan(assign=dict(live.assign)), blocks, None
        if held:  # the rest of the work goes on in the bay the car is in
            prev, _, blks, done = _resume_context(conn, ro_id, now, live, pinned, blocks)
            for rid, a in live.assign.items():
                prev.assign.setdefault(rid, a)  # an overdue forecast stays where the plan has it: only the jobs named move
            stall = Stall(ro_id, "received part", (Source("received", "Received", 0, 0),), done)
        pins = everyone - free
        plan = replan(shop, jobs, prev, now, stall, order=order, time_limit=SOLVE_SECONDS, pinned=pins, blocks=blks, deterministic=True)
        if plan is None:
            return None
        mine = plan.assign[ro_id]
        for tech, bay in ((cur.tech, cur.bay), (cur.tech, mine.bay), (mine.tech, cur.bay)):  # the same technician and bay where free
            if (tech, bay) == (mine.tech, mine.bay) or (held and bay != mine.bay):
                continue
            kept = replace(plan, assign={**plan.assign, ro_id: Assign(mine.start, mine.end, tech, bay)})
            try:
                validate(shop, jobs, kept, now, prev, stall, pins, blks)
            except AssertionError:
                continue
            return kept
        validate(shop, jobs, plan, now, prev, stall, pins, blks)
        return plan

    alone = solve(frozenset({ro_id}), ("sumend",))
    best = alone
    free = frozenset(j for j in others if j in live.assign and live.assign[j].start > now and j not in pinned
                     and not any(rid == j for rid, _ in repo.parts_blocked(conn)))
    if free:  # the jobs that plan moved may move again, as long as none ends later than it does now
        both = solve(free | {ro_id}, ("late", "tard", "sumend", "moves"))
        if (both is not None and all(both.assign[j].end <= live.assign[j].end for j in free)
                and (alone is None or both.assign[ro_id].end < alone.assign[ro_id].end)):
            best = both
    if best is None or best.assign[ro_id].end >= cur.end:
        return None
    by = {j.id: j for j in jobs}
    moved = [ro_id] + sorted(j for j in free if best.assign[j] != live.assign[j])
    changes = [{"ro_id": j, "description": by[j].desc, "due": by[j].due, "before": _as_dict(live.assign[j]), "after": _as_dict(best.assign[j])}
               for j in moved]
    return changes, held


def refresh_early(conn):
    """Work every open offer out again for the plan and the clock as they are now; one that is no use any more goes
    (spec 146 rule 10). Does not commit."""
    now, version = db.get_meta(conn, "now_min", 0), db.get_meta(conn, "plan_version", 1)
    for row in conn.execute("SELECT * FROM early_offers WHERE plan_version != ?", (version,)).fetchall():
        found = _sooner(conn, row["ro_id"], row["part"], now)
        if found is None:
            conn.execute("DELETE FROM early_offers WHERE ro_id = ?", (row["ro_id"],))
        else:
            conn.execute("UPDATE early_offers SET plan_version = ?, payload = ? WHERE ro_id = ?",
                         (version, json.dumps({"changes": found[0], "waiting_in_bay": found[1]}), row["ro_id"]))


def move_up(conn, ro_id, by=None):
    """The service manager takes the offer: the job goes where it can finish soonest from this moment (spec 146 rule 11).
    Returns the jobs that moved, this one first."""
    row = conn.execute("SELECT * FROM early_offers WHERE ro_id = ?", (ro_id,)).fetchone()
    now = db.get_meta(conn, "now_min", 0)
    found = _sooner(conn, ro_id, row["part"], now) if row else None
    if found is None:
        raise StallError(409, f"{ro_id} cannot finish sooner than it is planned now. Nothing changed.")
    changes, held = found
    mine, part = changes[0], row["part"]
    _apply_assignments(conn, {c["ro_id"]: c["after"] for c in changes})
    if held:
        conn.execute("UPDATE segments SET end_min = ? WHERE ro_id = ? AND kind = 'hold'", (mine["after"]["start_min"], ro_id))
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'moved_up', ?)",
                          (now, json.dumps({"ro_id": ro_id, "part": part, "came_min": row["came_min"], **mine["after"],
                                            "was_start_min": mine["before"]["start_min"], "was_end_min": mine["before"]["end_min"],
                                            "jobs_moved": [c["ro_id"] for c in changes[1:]], **_by(by)})))
    stalled = {"ro_id": ro_id, "description": mine["description"], "part_name": part, "in_progress": held, "job": mine["after"],
               "note": f" The {part[:1].lower() + part[1:]} came in at {repo.clock(row['came_min'])}."}
    vehicles = {r["id"]: r["vehicle"] for r in conn.execute("SELECT id, vehicle FROM repair_orders")}
    messages = []
    for c in changes:  # each customer hears the new time, or nothing when the car is ready by its promise after all
        ro, end, heard = c["ro_id"], c["after"]["end_min"], notices.told_or_waiting(conn, c["ro_id"])
        if heard is None or end == c["before"]["end_min"]:
            continue
        if end > c["due"]:
            text = words.customer_message(vehicles[ro], ro, c["due"], end, ro == ro_id)
        elif heard == "told":
            text = words.sooner_message(vehicles[ro], ro, end)
        else:
            notices.nothing_to_tell(conn, ro)
            continue
        messages.append({"ro_id": ro, "vehicle": vehicles[ro], "written_by": words.FIXED, "text": text})
    notices.after_receipt(conn, logged.lastrowid, now, changes, stalled, messages)
    conn.execute("DELETE FROM early_offers WHERE ro_id = ?", (ro_id,))
    db.bump_plan_version(conn)
    refresh_early(conn)
    return [c["ro_id"] for c in changes]


def receive_many(conn, items, by=None):
    """Several ordered parts are here at once: a delivery (spec 141 rule 1). Every one is checked before any is recorded,
    so one that cannot be recorded stops them all. Returns how many were new."""
    for i in items:
        src = _supplier_request(conn, i["ro_id"], i["part_id"], i["request_id"])
        if not (src["state"] == "received" and i["revision"] <= src["revision"]):  # already here: marking it again changes nothing
            _check_request_revision(src, i["revision"])
    return sum(answer(conn, i["ro_id"], i["part_id"], "received", i["request_id"], i["revision"], by) for i in items)


def confirm_late(conn, ro_id, part_id, arrives_min, request_id, revision, by=None):
    """Record a new arrival time that the plan can absorb."""
    src = _supplier_request(conn, ro_id, part_id, request_id)
    if src["state"] == "confirmed" and src["arrives_min"] == arrives_min and revision <= src["revision"]:
        start = conn.execute("SELECT start_min FROM assignments WHERE ro_id = ?", (ro_id,)).fetchone()["start_min"]
        return {"holds": True, "starts_min": start, "spare_min": start - arrives_min, "arrives_min": arrives_min}, False
    result = check_late(conn, ro_id, part_id, arrives_min, request_id, revision)
    if not result["holds"]:
        raise StallError(409, "The plan does not hold with that arrival time. Approve one of the new plans instead.")
    now = db.get_meta(conn, "now_min", 0)
    _forget_said(conn, ro_id, part_id)
    conn.execute("UPDATE sourced SET arrives_min = ?, state = 'confirmed', revision = revision + 1 WHERE request_id = ?",
                 (arrives_min, request_id))
    part = conn.execute("SELECT name FROM parts WHERE id = ?", (part_id,)).fetchone()["name"]
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'part_late_plan_holds', ?)",
                 (now, json.dumps({"ro_id": ro_id, "part": part, "old_arrives_min": src["arrives_min"], "arrives_min": arrives_min, "starts_min": result["starts_min"], "spare_min": result["spare_min"], **_by(by)})))
    db.bump_plan_version(conn)
    return result, True


def get(conn, proposal_id):
    row = conn.execute("SELECT * FROM proposals WHERE public_id = ?", (proposal_id,)).fetchone()
    if row is None:
        raise StallError(404, "There is no such proposal.")
    return {**json.loads(row["payload"]), "id": row["public_id"], "status": row["status"], "plan_version": row["plan_version"]}


_customer_message = words.customer_message  # the fixed wording for a customer (spec 103)


def words_for(conn, proposal_id, option_key):
    """The reason for one plan and its customer messages (spec 103). A model's words are written once and kept with the proposal."""
    p = get(conn, proposal_id)
    if p["status"] != "open":
        raise StallError(409, "This proposal is no longer open.")
    opt = next((o for o in p["options"] if o["key"] == option_key), None)
    if opt is None:
        raise StallError(422, "That plan option does not exist.")
    kept = (p.get("words") or {}).get(option_key)
    if kept:
        return kept
    ask = llm.reader()
    written = words.write(p, opt, ask)
    if ask is not None:  # fixed wording is the same every time; only a model's words need keeping
        payload = json.loads(conn.execute("SELECT payload FROM proposals WHERE public_id = ?", (proposal_id,)).fetchone()["payload"])
        payload.setdefault("words", {})[option_key] = written
        conn.execute("UPDATE proposals SET payload = ? WHERE public_id = ?", (json.dumps(payload), proposal_id))
        conn.commit()
    return written


def still_ahead(opt, ro_id, now):
    """Whether a plan made earlier can still be carried out as drawn at `now`: every other job it moves has not reached
    its old start or its new one, and the job it plans for has not reached its new start (spec 154 rule 6)."""
    return (opt["stalled_job"]["start_min"] >= now
            and all(c["before"]["start_min"] >= now and c["after"]["start_min"] >= now for c in opt["changes"] if c["ro_id"] != ro_id))


def _approve_now(conn, p, opt, now, by, decided_by):
    """Approve a plan made at an earlier shop time (spec 154 rule 6). It is worked out again from now with the source it
    chose, so the order is placed now and the part arrives when it really can. It is carried out if it still keeps as many
    promises at no more cost; otherwise the person is asked to look again."""
    moved_on = "The day moved on and this plan no longer holds as shown. See the plans again."
    try:
        if p["kind"] == "late_part":
            new_time = p.get("new_arrives_min")
            fresh = replan_late(conn, p["ro_id"], p["part_id"], p["request"]["request_id"], p["request"]["revision"],
                                arrives_min=new_time if new_time is not None and new_time > now else None,
                                cannot_supply=p.get("why") == "cannot_supply", force_source=opt["source_id"])
        else:
            fresh = propose(conn, p["ro_id"], p["part_id"], force_source=opt["source_id"], force_bay=p.get("forced_bay"))
    except StallError as error:
        raise StallError(409, moved_on) from error
    new = next((o for o in fresh["options"] if o["key"] == opt["key"]), fresh["options"][0])
    if new["source_id"] != opt["source_id"] or new["missed_promises"] > opt["missed_promises"] or new["cost"] > opt["cost"]:
        raise StallError(409, moved_on)
    return approve(conn, fresh["id"], new["key"], fresh["plan_version"], p["ro_id"], by, decided_by=decided_by)


def approve(conn, proposal_id, option_key, expected_version, expected_ro=None, by=None, *, decided_by="manager"):
    """Make one option the live plan, and record what was decided, and by whom."""
    try:
        p = get(conn, proposal_id)
    except StallError as error:
        if error.status != 404:
            raise
        raise StallError(409, "This proposal is no longer available. Refresh the day and open the current repair.") from error
    if (expected_version != p["plan_version"]
            or (expected_ro is not None and expected_ro != p["ro_id"])):
        raise StallError(409, "This repair changed. Refresh the day and open the current repair.")
    if p["status"] != "open":
        raise StallError(409, "This proposal is no longer open.")
    if p["plan_version"] != db.get_meta(conn, "plan_version", 1):
        raise StallError(409, "The plan changed after this proposal was made. Report the stall again.")
    opt = next((o for o in p["options"] if o["key"] == option_key), None)
    if opt is None:
        raise StallError(422, "That plan option does not exist.")
    live_now = db.get_meta(conn, "now_min", 0)
    if live_now > p["now_min"]:  # the clock ran on since the plans were made (spec 154 rule 6)
        return _approve_now(conn, p, opt, live_now, by, decided_by)
    now, ro_id, late = p["now_min"], p["ro_id"], p["kind"] == "late_part"
    if late:
        src = _supplier_request(conn, ro_id, p["part_id"], p["request"]["request_id"])
        _check_request_revision(src, p["request"]["revision"])
    _apply_assignments(conn, opt["assignments"])
    if p["in_progress"] and (late or p.get("retiming_hold")):
        conn.execute("UPDATE segments SET end_min = ? WHERE ro_id = ? AND kind = 'hold'", (opt["stalled_job"]["start_min"], ro_id))
    elif p["in_progress"] and opt.get("bay_decision") == "roll_out":
        # The car leaves the bay: what is left of the job (plus setting the car up again) is an ordinary job from here on.
        cur, rest = p["current"], opt["stalled_job"]
        conn.execute("INSERT INTO segments (ro_id, kind, start_min, end_min, tech_id, bay_id) VALUES (?, 'done', ?, ?, ?, ?)",
                     (ro_id, cur["start_min"], opt["rolled_out_until"], cur["technician"], cur["bay"]))
        conn.execute("UPDATE repair_orders SET minutes = ? WHERE id = ?",
                     (rest["end_min"] - rest["start_min"], ro_id))
    elif p["in_progress"]:
        cur = p["current"]
        conn.execute("INSERT INTO segments (ro_id, kind, start_min, end_min, tech_id, bay_id) VALUES (?, 'done', ?, ?, ?, ?)",
                     (ro_id, cur["start_min"], now, cur["technician"], cur["bay"]))
        conn.execute("INSERT INTO segments (ro_id, kind, start_min, end_min, tech_id, bay_id) VALUES (?, 'hold', ?, ?, NULL, ?)",
                     (ro_id, now, opt["stalled_job"]["start_min"], cur["bay"]))
    kept = late and opt["source_id"] == p["old_source_id"]
    if kept:  # the same source at a new time; if the source gave that time, that is its confirmation
        conn.execute("UPDATE sourced SET arrives_min = ?, state = CASE WHEN ? THEN 'confirmed' ELSE state END, revision = revision + 1 WHERE request_id = ?",
                     (opt["arrives_min"], p["why"] == "new_time", src["request_id"]))
    else:  # a new request; any earlier one for this part is cancelled
        said_no = late and p["why"] == "cannot_supply"
        claims.cancel(conn, ro_id, p["part_id"], p["qty"], give_back=not said_no)
        claims.place(conn, ro_id, p["part_id"], p["qty"], opt["source_id"], opt["source_name"], opt["arrives_min"], opt["cost"], now,
                     moved_from=p["old_source_id"] if late else None)
        if decided_by == "parts":
            conn.execute("UPDATE sourced SET state = 'confirmed' WHERE ro_id = ? AND part_id = ?", (ro_id, p["part_id"]))
    # The words that were on the card when the manager approved, or the fixed wording if the card never asked (spec 103 rule 8).
    # Jobs still blocked by another missing part are already left out of the customer messages (unresolved_parts, set in _store).
    said = (p.get("words") or {}).get(option_key) or words.fixed(p, opt)
    messages = [{"ro_id": m["ro_id"], "text": m["text"], "written_by": m["written_by"]} for m in said["messages"]]
    detail = {"ro_id": ro_id, "part": p["part_name"], "source": opt["source_name"], "arrives_min": opt["arrives_min"], "cost": 0 if kept else opt["cost"],
              "option": opt["title"], "missed_promises": opt["missed_promises"], "late_minutes": opt["late_minutes"],
              "jobs_moved": [c["ro_id"] for c in opt["changes"]],
              "bay_blocked_min": opt["bay_blocked_min"], "bay_decision": opt.get("bay_decision"), "bay_note": opt.get("bay_note"),
              "proven_best": opt["proven_best"],
              "needed_a_person_because": opt.get("needs_you", []), "decided_by": decided_by, **_by(by),
              "reason": said["reason"], "reason_by": said["reason_by"],
              "customer_messages": messages, "messages_written_by": words.written_by(messages)}
    wait = p.get("no_replan")
    if wait:  # what the card compared the plan with, kept so the day's plans can be added up (spec 137 rule 1)
        detail["if_nobody_replans"] = {"source": wait["source_name"], "arrives_min": wait["arrives_min"], "cost": wait.get("cost"),
                                       "missed_promises": wait["missed_promises"], "late_minutes": wait["late_minutes"]}
    if late:
        detail.update(old_arrives_min=p["old_arrives_min"], why=p["why"])
    if late and not kept:
        detail.update(old_source=p["old_source_name"],
                      to_do_by_hand=[f"Cancel the request with {p['old_source_name']}.", f"Order {p['part_name']} from {opt['source_name']}."])
    kind = "stall_resolved" if not late else "part_late_replanned" if kept else "source_switched"
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, ?, ?)", (now, kind, json.dumps(detail)))
    notices.after_approval(conn, logged.lastrowid, now, p, opt, said)  # the technicians it moves, and the customers to tell (spec 125)
    if not kept:  # the store asked before lends nothing now, so there is nothing of its to replace (spec 153 rule 5)
        notices.close_restock(conn, ro_id)
    if not kept and conn.execute("SELECT 1 FROM stores WHERE id = ? AND is_home = 0", (opt["source_id"],)).fetchone():
        notices.restock(conn, logged.lastrowid, now, ro_id, p["part_name"], opt["source_name"])  # the lender is made whole (spec 151)
    if late and not kept:  # the request with the old source is the parts counter's to cancel (spec 141 rule 6)
        notices.cancel_old(conn, logged.lastrowid, now, ro_id, p["part_name"], p["old_source_name"], opt["source_name"])
    conn.execute("DELETE FROM reported_shortages WHERE ro_id = ? AND part_id = ?", (ro_id, p["part_id"]))
    _forget_said(conn, ro_id, p["part_id"])
    conn.execute("UPDATE proposals SET status = 'approved' WHERE public_id = ?", (proposal_id,))
    db.set_meta(conn, "plan_version", p["plan_version"] + 1)
    return detail


def dismiss(conn, proposal_id):
    get(conn, proposal_id)
    conn.execute("UPDATE proposals SET status = 'dismissed' WHERE public_id = ? AND status = 'open'", (proposal_id,))
    conn.commit()
