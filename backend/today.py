"""Today, the service manager's first page (spec 132).

How many promises are safe, what is stuck, what is on its way and which bays are free, in one
read of the day. Nothing here changes the day.
"""
from . import impact, precheck, repo

DUE_NEXT = 6  # how many promises "Promised next" lists


def group(order):
    """Which of the three groups an order is in (rule 3): late, at risk or on time."""
    if order["late"]:
        return "late"
    waiting = any(p["shortfall"] or p["reported_missing"] or (p["request"] or {}).get("chase") for p in order["parts"])
    return "at_risk" if (waiting or order["over_min"]) and order["status"] != "done" else "on_time"  # running over: spec 139 rule 7


def _lower(name):
    return name[:1].lower() + name[1:]


def _why(order, state):
    """One line on why a promise is late or at risk (rule 9)."""
    if order["over_min"]:  # somebody started it and it is past its planned end (spec 139 rule 10)
        promised = f", promised {repo.clock(order['promise_min'])}" if state == "late" else ""
        return f"Running {order['over_min']} min over its planned finish of {repo.clock(order['end_min'])}{promised}."
    if state == "late" and order["done_min"] is not None:
        return f"Finished {repo.clock(order['done_min'])}, promised {repo.clock(order['promise_min'])}."
    if state == "late" and order.get("stuck_since_min") is not None and order["end_min"] <= order["promise_min"]:
        missing = next((p for p in order["parts"] if p["shortfall"] or p["reported_missing"] or (p["request"] and p["request"]["state"] != "received")), None)
        what = f"the {_lower(missing['name'])}" if missing else "a part"
        return f"Waiting for {what} since its planned start at {repo.clock(order['stuck_since_min'])}. Promised ready at {repo.clock(order['promise_min'])}."
    if state == "late":
        return f"Planned finish {repo.clock(order['end_min'])}, promised {repo.clock(order['promise_min'])}."
    for p in order["parts"]:
        request, name = p["request"], _lower(p["name"])
        if request and request["chase"] == "no_answer":
            return f"{request['source_name']} has not confirmed the {name}, due {repo.clock(request['arrives_min'])}."
        if request and request["chase"] == "not_here":
            return f"The {name} from {request['source_name']} was due {repo.clock(request['arrives_min'])} and is not here."
        if p["reported_missing"]:
            return f"The {name} is missing, and none is ordered."  # true whether somebody reported it or the plan is being made ahead (spec 148 rule 5)
        if p["shortfall"] == "claimed_by_earlier_jobs":  # the shelf has some: say so, or Stock seems to disagree (spec 147 rule 5)
            return f"Earlier jobs take the {name} on the shelf, and none is ordered for this one."
        if p["shortfall"]:
            return f"No {name} on the shelf, and none ordered."
    return ""


NEAR_MIN = 30  # a job that has started or starts this soon has its car with the technician (as in roles)


def _whose(order, state, now, fixes):
    """Who has a promise that is at risk, in one line, so a row is never left with no owner (spec 147 rule 5)."""
    if order["over_min"]:
        return ""
    if state == "late":  # late because it waits for a part nobody has planned around: that is the service manager's (spec 153 rule 4)
        stuck = order.get("stuck_since_min") is not None and order["done_min"] is None
        return "It needs a plan from you." if stuck and not any(p["request"] for p in order["parts"]) else ""
    if state != "at_risk":
        return ""
    for p in order["parts"]:
        request = p["request"]
        if request and request.get("said") and request["said"]["why"] != "no_answer":
            return "It needs a new plan from you."
        if request and request["chase"]:
            return "The parts counter is chasing it."
        if p["parts_review"]:
            return "The parts counter is checking the local vendor."
        if p["reported_missing"]:
            return "It needs a plan from you."
        if p["shortfall"]:
            fix = fixes.get((order["id"], p["part_id"]))
            if fix and fix.get("over_limit"):
                return f"{fix['source_name']} can get it here in time, above the parts counter's limit: yours to order."
            if fix:
                return f"The parts counter can order it from {fix['source_name']} in time."
            if order["start_min"] is not None and order["start_min"] - now <= NEAR_MIN:
                return f"{order['technician']} has it to report. You can plan it now."
            return "No source gets it here in time. You can plan it now."
    return ""


def part_due(order):
    """When a job waiting in its bay without a plan can go on: when its last ordered part is due, if any is ordered."""
    due = [p["request"]["arrives_min"] for p in order["parts"] if p["request"] and p["request"]["state"] != "received"]
    return max(due) if due else None


def _bays(day):
    """Every bay as it is right now (rule 6)."""
    now, orders = day["now_min"], {o["id"]: o for o in day["orders"]}
    planned = [o for o in day["orders"] if o["start_min"] is not None]
    out = []
    for bay in day["bays"]:
        here = [s for s in day["segments"] if s["bay"] == bay["id"] and s["start_min"] <= now < s["end_min"]]
        held = next((s for s in here if s["kind"] == "hold"), None)  # taken apart, and waiting in the bay for its part
        leaving = next((s for s in here if s["kind"] == "done"), None)  # still being made ready to roll out
        # A started job running past its planned end is still in its bay (spec 139 rule 5).
        job = next((o for o in planned if o["bay"] == bay["id"] and o["over_min"] > 0), None) or \
            next((o for o in planned if o["bay"] == bay["id"] and o["start_min"] <= now < o["end_min"]
                  and o["status"] in ("in_progress", "waiting_for_part")), None) or \
            next((o for o in planned if o["bay"] == bay["id"] and o.get("stuck_since_min") is not None
                  and o["status"] == "waiting_for_part"), None)  # its time has passed and it is still waiting (spec 153 rule 4)
        if held:
            o = orders[held["ro_id"]]
            state, technician, until = "waiting_for_part", o["technician"], held["end_min"]
        elif leaving:
            o = orders[leaving["ro_id"]]
            state, technician, until = "working", leaving["technician"], leaving["end_min"]
        elif job:
            o, technician = job, job["technician"]
            state, until = ("working", None if job["over_min"] else job["end_min"]) if job["status"] == "in_progress" else ("waiting_for_part", part_due(job))
        else:
            o, state, technician, until = None, "free", None, None
        ahead = [x for x in planned if x["bay"] == bay["id"] and x["start_min"] >= now and x["status"] != "done" and x is not o]
        nxt = min(ahead, key=lambda x: (x["start_min"], x["id"])) if ahead else None
        out.append({"id": bay["id"], "name": bay["name"], "kind": bay["kind"], "state": state,
                    "ro_id": o["id"] if o else None, "description": o["description"] if o else None,
                    "technician": technician, "until_min": until,
                    "next": {"ro_id": nxt["id"], "start_min": nxt["start_min"]} if nxt else None})
    return out


def run(conn):
    day = repo.day(conn)
    orders = day["orders"]
    groups = {o["id"]: group(o) for o in orders}
    on_the_way = sorted(
        ({"ro_id": o["id"], "part_id": p["part_id"], "part_name": p["name"], "source_name": p["request"]["source_name"],
          "arrives_min": p["request"]["arrives_min"], "state": p["request"]["state"], "chase": p["request"]["chase"]}
         for o in orders for p in o["parts"] if p["request"] and p["request"]["state"] != "received"),
        key=lambda w: (w["arrives_min"], w["ro_id"], w["part_id"]))
    # "Promised next" is what is still ahead: a promise already missed is in the list to watch, not here (spec 153 rule 4).
    still_open = sorted((o for o in orders if o["status"] != "done" and not (o["late"] and o["promise_min"] < day["now_min"])),
                        key=lambda o: (o["promise_min"], o["id"]))
    count = lambda status: sum(o["status"] == status for o in orders)
    fixes = {(f["ro_id"], f["part_id"]): f["fix"] for f in precheck.run(conn)["flagged"]}
    to_watch = sorted((o for o in orders if groups[o["id"]] != "on_time"), key=lambda o: (groups[o["id"]] != "late", o["promise_min"], o["id"]))
    return {
        "now_min": day["now_min"],
        "promises": {"total": len(orders), **{g: sum(v == g for v in groups.values()) for g in ("on_time", "at_risk", "late")}},
        "work": {"done": count("done"), "in_progress": count("in_progress"), "waiting_for_part": count("waiting_for_part"),
                 "to_start": count("scheduled") + count("unplanned")},
        "bays": _bays(day),
        "parts_on_the_way": on_the_way,
        "parts_spend": round(conn.execute("SELECT COALESCE(SUM(cost), 0) FROM sourced").fetchone()[0], 2),
        "replanning": impact.run(conn),  # what today's approved plans saved against waiting (spec 137)
        "watch": [{"ro_id": o["id"], "customer": o["customer"], "vehicle": o["vehicle"], "description": o["description"],
                   "promise_min": o["promise_min"], "end_min": o["end_min"], "state": groups[o["id"]], "why": _why(o, groups[o["id"]]),
                   "whose": _whose(o, groups[o["id"]], day["now_min"], fixes), "over_min": o["over_min"]} for o in to_watch],
        "due_next": [{"ro_id": o["id"], "customer": o["customer"], "vehicle": o["vehicle"], "description": o["description"],
                      "promise_min": o["promise_min"], "end_min": o["end_min"], "state": groups[o["id"]]} for o in still_open[:DUE_NEXT]],
    }
