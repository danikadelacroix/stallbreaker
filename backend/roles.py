"""What waits on each role, and whose turn it is on the stalled job (spec 122).

Three demo roles share one day: the technician reports, the service manager decides, the parts
counter gets the part in. This module reads the day, the parts check, the open decision and the
log, and says what waits on each of them and where the current stall is between them. It reads
only: nothing here changes the day.
"""
import json

from . import agent, db, notices, precheck, repo, sourcing
from .repo import clock

NEAR_MIN = 30  # a job that has started or starts this soon has its car with the technician
DECISIONS = ("stall_resolved", "part_late_replanned", "source_switched")


def _part(order, part_id):
    return next((p for p in order["parts"] if p["part_id"] == part_id), None)


def _lower(name):
    return name[:1].lower() + name[1:]


def _item(kind, order, part_id, part_name, text, **extra):
    return {"kind": kind, "ro_id": order["id"] if order else None, "part_id": part_id, "part_name": part_name,
            "technician": order["technician"] if order else None, "text": text, **extra}


def _came_early(conn, orders):
    """Jobs whose part came in before the plan expected it and that could finish sooner: the service manager's to move up
    (spec 146 rule 9). Only what was worked out for the plan as it is now is shown."""
    out = []
    for row in conn.execute("SELECT * FROM early_offers WHERE plan_version = ? ORDER BY came_min, ro_id", (db.get_meta(conn, "plan_version", 1),)):
        o, offer = orders.get(row["ro_id"]), json.loads(row["payload"])
        if o is None or not offer.get("changes"):
            continue
        mine, others = offer["changes"][0], offer["changes"][1:]
        was, to = mine["before"], mine["after"]
        ready = f"ready at {clock(to['end_min'])}, not {clock(was['end_min'])} (promised {clock(mine['due'])})"
        if offer.get("waiting_in_bay"):
            where = (f"{o['id']} is waiting in {to['bay']} until {clock(was['start_min'])}: work can go on at {clock(to['start_min'])} "
                     f"with {to['technician']}, and the car can be {ready}.")
        else:
            where = (f"{o['id']} is planned for {clock(was['start_min'])}: it can start at {clock(to['start_min'])} in {to['bay']} "
                     f"with {to['technician']} and be {ready}.")
        moves = [{"ro_id": c["ro_id"],
                  "text": f"{c['ro_id']} moves from {c['before']['bay']} at {clock(c['before']['start_min'])} to {c['after']['bay']} at {clock(c['after']['start_min'])}"
                          + (f" with {c['after']['technician']}" if c["after"]["technician"] != c["before"]["technician"] else "")}
                 for c in others]
        also = " ".join(m["text"] + "." for m in moves) or "No other job moves."
        out.append({**_item("move_up", o, None, row["part"], f"The {_lower(row['part'])} came in at {clock(row['came_min'])}. {where} {also}",
                            title=f"{o['id']} · can start {clock(to['start_min'])}", start_min=to["start_min"], end_min=to["end_min"],
                            was_end_min=was["end_min"], bay=to["bay"], moves=moves), "technician": to["technician"]})
    return out


def now(conn, role="manager", me=None):
    """Everything spec 122 shows: the journey, each role's to-do list, and what waits for a technician's report.
    The service manager is sent all of it. A technician (`me`) is sent their own to-dos and the stall of their own job;
    the parts counter its own list and the journey, with no message drafted for a customer (spec 138 rules 7, 9)."""
    day = repo.day(conn)
    t = day["now_min"]
    orders = {o["id"]: o for o in day["orders"]}
    check = precheck.run(conn)
    reported = {(r["ro_id"], r["part_id"]) for r in conn.execute("SELECT ro_id, part_id FROM reported_shortages")}
    dismissed = {(r["ro_id"], r["part_id"]) for r in conn.execute("SELECT ro_id, part_id FROM proposals WHERE status = 'dismissed'")}
    open_id = day["open_proposal_id"]
    proposal = conn.execute("SELECT * FROM proposals WHERE public_id = ?", (open_id,)).fetchone() if open_id else None
    open_key = (proposal["ro_id"], proposal["part_id"]) if proposal else None

    # Shortages no source can fix in time: the technician's to report if the car is with them, otherwise the manager's to plan.
    report, plan_ahead, redecide, fresh, stuck = [], [], [], [], []
    for f in check["flagged"]:
        key, o = (f["ro_id"], f["part_id"]), orders[f["ro_id"]]
        if f["fix"] or key == open_key:
            continue
        name = _lower(f["part_name"])
        if key in reported and key in dismissed:
            redecide.append(_item("redecide", o, f["part_id"], f["part_name"],
                                  f"{o['id']}'s {name} was reported missing and its plans were dismissed. It still needs a plan."))
        elif key in reported:
            fresh.append(_item("reported", o, f["part_id"], f["part_name"], f"{o['id']}'s {name} was reported missing. It needs a plan."))
        elif f["already_started"] or f["start_min"] - t <= NEAR_MIN:
            when = "started" if f["already_started"] else "starts"
            report.append(_item("report", o, f["part_id"], f["part_name"],
                                f"{o['id']} {_lower(o['description'])} {when} {clock(f['start_min'])} and the {name} is not on the shelf.",
                                start_min=f["start_min"]))
            if f["start_min"] < t:  # its start has passed and nobody reported it: the service manager is not left waiting for a report (spec 153 rule 3)
                stuck.append(_item("waiting", o, f["part_id"], f["part_name"],
                                   f"{o['id']} has waited for the {name} since {clock(f['start_min'])}, and none is ordered. It needs a plan.",
                                   start_min=f["start_min"]))
        else:
            plan_ahead.append(_item("plan_ahead", o, f["part_id"], f["part_name"],
                                    f"{o['id']} starts {clock(f['start_min'])} and no safe source can get the {name} there in time. Plan it now.",
                                    start_min=f["start_min"]))

    parts_review = []
    vendor = sourcing.primary_vendor(conn)
    for (ro_id, part_id), reason in repo.shortage_reviews(conn).items():
        if (ro_id, part_id) == open_key:
            continue
        order = orders[ro_id]
        part = next(p for p in order["parts"] if p["part_id"] == part_id)
        if part.get("request") and part["request"]["state"] == "received":
            continue
        if reason:
            fresh.append(_item("reported", order, part_id, part["name"], reason + " It needs a plan."))
        else:
            quote = (f"Confirm the price and delivery time with {vendor['name']}."
                     if vendor else "There is no local vendor configured.")
            parts_review.append(_item("review_shortage", order, part_id, part["name"], quote, cost=vendor["surcharge"] if vendor else None,
                                      lead_minutes=vendor["lead_minutes"] if vendor else None))

    manager = []
    if proposal:
        p = json.loads(proposal["payload"])
        o = orders.get(proposal["ro_id"])
        name, old = _lower(p["part_name"]), p.get("old_source_name")
        why = {"cannot_supply": f"{old} cannot supply its {name}.", "no_answer": f"{old} has not answered about its {name}.",
               "new_time": f"{old} now says {clock(p.get('new_arrives_min') or 0)} for its {name}."}.get(p.get("why"), f"Its {name} is late.") \
            if p.get("kind") == "late_part" else f"Its {name} was reported missing at {clock(p['reported_min'])}." if p.get("reported_min") is not None \
            else f"StallBreaker saw it would be short of its {name} at {clock(p['spotted_min'])}." if p.get("prepared_by") \
            else f"It will be short of its {name}. Nobody has reported it yet: you are planning ahead."
        manager.append(_item("decide", o, proposal["part_id"], p["part_name"], f"{proposal['ro_id']}: {why} Plans are ready to compare.",
                             proposal_id=proposal["public_id"]))
    # What a source said that the plan cannot absorb stays on the list until it is decided, whatever became of its plans (spec 147 rule 1).
    for o in day["orders"]:
        for part in o["parts"]:
            r = part.get("request")
            news = r and r.get("said")
            if not news or o["status"] == "done" or (o["id"], part["part_id"]) == open_key:
                continue
            name, source = _lower(part["name"]), r["source_name"]
            ahead = news["why"] == "new_time" and news["arrives_min"] >= t
            why = (f"{source} cannot supply its {name}." if news["why"] == "cannot_supply"
                   else f"{source} now says {clock(news['arrives_min'])} for its {name}." if news["why"] == "new_time"
                   else f"{source} has not answered about its {name}.")
            manager.append(_item("late_part", o, part["part_id"], part["name"], f"{o['id']}: {why} It needs a new plan.",
                                 request={"request_id": r["request_id"], "revision": r["revision"]}, why=news["why"],
                                 arrives_min=news["arrives_min"] if ahead else None))
    # What approved plans still ask of people (spec 125): technicians to see a moved job, the manager to tell a customer.
    seen_first, to_tell, said, cancels, flagged, restocks, replies = [], [], [], [], [], [], []
    for n in notices.waiting(conn):
        item = {"kind": n["kind"], "ro_id": n["ro_id"], "part_id": None, "part_name": None, "technician": n["who"],
                "title": n["title"], "text": n["text"], "notice_id": n["id"]}
        if n["kind"] == notices.CUSTOMER_ASK:  # the customer's to answer on their own page (spec 156)
            continue
        if n["kind"] == notices.CUSTOMER_REPLY:  # what a customer said (spec 156 rule 6)
            replies.append({**item, "what": n["written_by"]})
            continue
        if n["kind"] in (notices.TECHNICIAN, notices.PART_HERE, notices.CUSTOMER_ANSWER):
            seen_first.append(item)
        elif n["kind"] == notices.NOTE:  # a technician's own words, for the manager to see (spec 140)
            said.append({**item, "ro_id": n["ro_id"] or None})
        elif n["kind"] == notices.FLAG:  # one of four things said about a job with one tap (spec 145)
            flagged.append({**item, "what": n["written_by"]})
        elif n["kind"] == notices.CANCEL:  # the old request, for the parts counter to cancel (spec 141)
            cancels.append(item)
        elif n["kind"] == notices.RESTOCK:  # a lent part to replace: after what today's jobs wait on (spec 151 rule 4)
            restocks.append(item)
        else:
            to_tell.append({**item, "written_by": n["written_by"]})
    to_plan = redecide + plan_ahead
    # What StallBreaker did on its own, while it can still be undone (spec 155 rule 7).
    manager += [_item("agent_did", None, None, None, a["what"], action_id=a["id"], at_min=a["at_min"], title=f"At {clock(a['at_min'])}")
                for a in agent.undoable(conn)]
    manager += _came_early(conn, orders) + replies + to_tell + fresh + stuck + to_plan
    if check["over_limit"]:  # parts that can arrive in time but cost more than the parts counter may spend (spec 141 rule 7)
        n, cost, limit = check["over_limit"], check["over_limit_cost"], check["spend_limit"]
        manager.append(_item("approve_spend", None, None, None,
                             f"{n} {'part' if n == 1 else 'parts'} can arrive before {'its job starts' if n == 1 else 'their jobs start'}, "
                             f"but {'costs' if n == 1 else 'each costs'} more than the ${limit} the parts counter may spend: ${cost:.0f} in all.",
                             count=n, cost=cost))
    flagged.sort(key=lambda i: notices.FLAGS.index(i["what"]) if i["what"] in notices.FLAGS else len(notices.FLAGS))
    manager += flagged + said  # "I need help" first, and all four before plain notes (spec 145 rule 7)

    chase, confirm, handed = [], [], []
    for o in day["orders"]:
        if o["status"] == "done":
            continue
        for p in o["parts"]:
            r = p.get("request")
            if not r or r["state"] == "received":
                continue
            name = _lower(p["name"])
            extra = {"source_name": r["source_name"], "arrives_min": r["arrives_min"], "chase": r["chase"],
                     "request": {"request_id": r["request_id"], "revision": r["revision"]}}
            news = r.get("said")
            if news and news["why"] != "no_answer":  # the source's news is with the service manager: nothing to confirm here (spec 147 rule 2)
                told = "cannot supply" if news["why"] == "cannot_supply" else f"now says {clock(news['arrives_min'])} for"
                handed.append(_item("with_manager", o, p["part_id"], p["name"],
                                    f"{r['source_name']} {told} the {name} for {o['id']}. The service manager is picking a new plan.", **extra))
            elif r["chase"] == "not_here":
                chase.append(_item("chase", o, p["part_id"], p["name"],
                                   f"The {name} for {o['id']} from {r['source_name']} was due {clock(r['arrives_min'])} and is not here. Chase it.", **extra))
            elif r["chase"] == "no_answer":
                chase.append(_item("chase", o, p["part_id"], p["name"],
                                   f"{r['source_name']} has not confirmed the {name} for {o['id']}, due {clock(r['arrives_min'])}. Ask them now.", **extra))
            elif r["state"] == "requested":
                confirm.append(_item("confirm", o, p["part_id"], p["name"],
                                     f"Get {r['source_name']} to confirm the {name} for {o['id']}, due {clock(r['arrives_min'])}.", **extra))
    parts = parts_review + cancels + sorted(chase, key=lambda i: i["arrives_min"])
    if check["fixable_without_replan"]:
        n, cost = check["fixable_without_replan"], check["fix_cost"]
        parts.append(_item("order_ahead", None, None, None,
                           f"{n} {'part' if n == 1 else 'parts'} can be ordered now and arrive before {'its job starts' if n == 1 else 'their jobs start'}: ${cost:.0f} in all.",
                           count=n, cost=cost))
    parts += sorted(confirm, key=lambda i: i["arrives_min"]) + handed + restocks

    deciding = manager[0] if proposal else None
    if role == "technician":
        own = lambda items: [i for i in items if i["technician"] == me]
        return {"now_min": t, "journey": _journey(conn, orders, t, proposal, deciding, fresh, report, to_plan, parts_review, me),
                "todo": {"technician": own(seen_first + report), "manager": [], "parts": []}, "later": own(report), "unseen": own(seen_first)}
    journey = _journey(conn, orders, t, proposal, deciding, fresh, report, to_plan, parts_review)
    if role == "parts":
        return {"now_min": t, "journey": journey, "todo": {"technician": [], "manager": [], "parts": parts}, "later": [], "unseen": []}
    return {"now_min": t, "journey": journey,
            "todo": {"technician": seen_first + report, "manager": manager, "parts": parts},
            "later": [i for i in report if i["start_min"] >= t], "unseen": seen_first}


def _journey(conn, orders, t, proposal, deciding, fresh, report, to_plan, parts_review, me=None):
    """Where one stalled job is between the three roles (spec 122 rule 10, spec 127 rules 3 to 5).
    `technician` names whose job it is when it is a technician's turn, so only that technician is told it is theirs.
    With `me`, a technician is asking: only their own jobs count, and the words speak to them (spec 138 rule 7)."""
    def at(step, owner, i, says, technician=None):
        return {"step": step, "owner": owner, "ro_id": i["ro_id"], "part_id": i["part_id"], "part_name": i["part_name"],
                "technician": technician, "says": says, "starts_min": None}
    if me is not None:
        theirs = lambda items: [i for i in items if i["technician"] == me]
        fresh, report, to_plan, parts_review = theirs(fresh), theirs(report), theirs(to_plan), theirs(parts_review)
        if deciding and deciding["technician"] != me:
            proposal = deciding = None
    if proposal:
        d = deciding
        name = _lower(d["part_name"])
        return at(2, "manager", d, f"Your job {d['ro_id']} is short of the {name}. The service manager is picking a plan." if me
                  else f"{d['ro_id']} is short of the {name}. The service manager picks a plan.")
    if fresh:
        i = fresh[0]
        whose = "Your" if me else f"{i['technician']}'s"
        return at(2, "manager", i, f"{whose} job {i['ro_id']} is short of the {_lower(i['part_name'])}. "
                                   "It was reported, and the service manager makes a plan.")
    if parts_review:
        i = parts_review[0]
        return at(2, "parts", i, f"The parts counter is checking the local vendor for {i['ro_id']}’s {_lower(i['part_name'])}.")
    last = _last_decided(conn, orders, me)
    if last:
        o, p = last
        r = p["request"]
        if r and r["state"] != "received":
            item = {"ro_id": o["id"], "part_id": p["part_id"], "part_name": p["name"]}
            name = _lower(p["name"]) + (f" for your job {o['id']}" if me else "")
            news = r.get("said")
            if news and news["why"] != "no_answer":
                told = "cannot supply" if news["why"] == "cannot_supply" else f"now says {clock(news['arrives_min'])} for"
                return at(2, "manager", item, f"{r['source_name']} {told} the {name}. The service manager {'is picking' if me else 'picks'} a new plan.")
            if t > r["arrives_min"]:
                return at(3, "parts", item, f"The {name} from {r['source_name']} was due {clock(r['arrives_min'])} and is not here yet. "
                                            "The parts counter chases it.")
            news = "confirmed" if r["state"] == "confirmed" else "has the order for"
            return at(3, "parts", item, f"{r['source_name']} {news} the {name}, due {clock(r['arrives_min'])}. "
                                        "The parts counter gets it confirmed and in.")
    if report:
        i = report[0]
        tech = i["technician"]
        whose = "Your" if me else f"{tech}'s"
        return at(1, "technician", i, f"{whose} job {i['ro_id']} has no {_lower(i['part_name'])}. It has not been reported yet.", tech)
    if to_plan:
        i = to_plan[0]
        job = f"Your job {i['ro_id']}" if me else i["ro_id"]
        return at(2, "manager", i, f"{job} will be short of the {_lower(i['part_name'])}. The service manager can plan it now.")
    if last:
        o, p = last
        working = o["status"] != "done" and o["start_min"] is not None
        works = "You work" if me else f"{o['technician']} works"
        where = f"{works} on {o['id']} {clock(o['start_min'])} to {clock(o['end_min'])} in {o['bay']}." if working else f"{o['id']} is done."
        # Back to work is true once the job can go on: not while its start is still ahead (spec 151 rule 6).
        ahead = working and o["status"] != "in_progress" and o["start_min"] > t
        return {**at(4, "technician", {"ro_id": o["id"], "part_id": p["part_id"], "part_name": p["name"]},
                     f"The {_lower(p['name'])} is here. {where}", o["technician"] if working else None), "starts_min": o["start_min"] if ahead else None}
    return {"step": None, "owner": None, "ro_id": None, "part_id": None, "part_name": None, "technician": None, "starts_min": None,
            "says": "None of your jobs is stalled." if me else "Nothing is stalled. Every job has its parts or a plan."}


def _last_decided(conn, orders, me=None):
    """The order and part of the latest approved plan, if its job is still on the day. With `me`, the latest for one of that technician's jobs."""
    for row in conn.execute(f"SELECT detail FROM audit_log WHERE kind IN ({','.join('?' * len(DECISIONS))}) ORDER BY id DESC", DECISIONS):
        detail = json.loads(row["detail"])
        o = orders.get(detail.get("ro_id"))
        if me is not None and (o is None or o["technician"] != me):
            continue
        p = next((p for p in o["parts"] if p["name"] == detail.get("part")), None) if o else None
        return (o, p) if p else None
    return None

