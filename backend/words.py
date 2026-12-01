"""Why this plan, and what the customer is told (spec 103).

The solver has already chosen and checked the plan. This module only words it: a reason of at
most two sentences for the service manager, and a draft message for each customer whose promise
the plan newly misses. With no model set up the wording is fixed and built from the plan's own
facts. With a model, its text is used only if every time, number and repair order in it is in
the facts it was given; a piece that fails is replaced by the fixed wording for that piece.
Nothing here changes a plan, and nothing is sent to a customer.
"""
import json
import re

from . import llm
from .repo import clock

FIXED = "fixed wording"
REASON_MAX, MESSAGE_MAX = 320, 400

SYSTEM = (
    "You write for the service manager of a car dealership. You are given the facts of one re-plan that a solver has already chosen and checked. "
    "Write 'reason': at most two plain sentences, under 300 characters, on why this source and this plan, set against the other sources or against nobody re-planning. "
    "Write 'messages': one short, polite message for each customer in customers_to_tell and for nobody else, naming their repair order, "
    "saying when the car will now be ready and when it was promised, with an apology. "
    "Use only the facts given. Never invent or change a time, a number or a repair order, and write times exactly as given (HH:MM). "
    "In a customer message never mention money, another repair order, or the name of where the part comes from. Never suggest a different plan."
)
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["reason", "messages"],
          "properties": {"reason": {"type": "string"},
                         "messages": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["ro_id", "text"],
                                                                  "properties": {"ro_id": {"type": "string"}, "text": {"type": "string"}}}}}}

_TIME = re.compile(r"\b\d{1,2}:\d{2}\b")
_RO = re.compile(r"\bRO-\d+\b")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _lower(name):
    return name[:1].lower() + name[1:]


def customer_message(vehicle, ro_id, promise_min, end_min, waiting_for_part):
    """The fixed wording for a customer. Only the customer whose car is waiting for the part is told about a part."""
    why = ("a part for the repair had to be brought in from another location" if waiting_for_part
           else "we had to re-arrange today's work after a delay on another repair")
    return (f"Update on your {vehicle} ({ro_id}): {why}. "
            f"It will be ready at {clock(end_min)}, not {clock(promise_min)} as promised. We are sorry for the delay.")


def who_to_tell(p, opt):
    """Customers whose promise this plan newly misses. One whose time still depends on another unconfirmed part gets no message yet."""
    provisional = {part["ro_id"] for part in opt.get("unresolved_parts", [])}
    return [o for o in opt["late_orders"] if (not o["late_before"] or o["ro_id"] == p["ro_id"]) and o["ro_id"] not in provisional]


def _fixed_reason(p, opt):
    part, source, at = _lower(p["part_name"]), opt["source_name"], clock(opt["arrives_min"])
    late = p["kind"] == "late_part"
    if late and opt["source_id"] == p.get("old_source_id"):
        first = f"Staying with {source}: the {part} is now due {at}."
    elif late:
        first = f"Switching to {source} gets the {part} here at {at}."
    else:
        safe = [s["outcome"]["arrives_min"] for s in p.get("sources", []) if s.get("available") and s.get("safe") and s.get("outcome")]
        earliest = bool(safe) and opt["arrives_min"] <= min(safe)
        first = f"{source} gets the {part} here at {at}{', the earliest any safe source can' if earliest else ''}."
    nr = p["no_replan"]

    def missed(n):
        return f"{n} {'promise' if n == 1 else 'promises'}"

    def outcome(n, minutes):
        if not n and not minutes:
            return "no promise is missed and no job runs late"
        lost = "no promise is missed" if not n else f"{missed(n)} {'is' if n == 1 else 'are'} missed"
        return f"{lost} and jobs run {minutes} minutes late in all"
    second = f"With this plan {outcome(opt['missed_promises'], opt['late_minutes'])}"
    if (opt["missed_promises"], opt["late_minutes"]) != (nr["missed_promises"], nr["late_minutes"]):
        second += f", against {missed(nr['missed_promises'])} and {nr['late_minutes']} minutes if nobody re-plans"
    second += "."
    return f"{first} {second}"


def fixed(p, opt):
    """The words with no model: built from the plan's own facts."""
    return {"option": opt["key"], "reason": _fixed_reason(p, opt), "reason_by": FIXED,
            "messages": [{"ro_id": o["ro_id"], "vehicle": o["vehicle"], "written_by": FIXED,
                          "text": customer_message(o["vehicle"], o["ro_id"], o["promise_min"], o["end_min"], o["ro_id"] == p["ro_id"])}
                         for o in who_to_tell(p, opt)],
            "fell_back_because": None}


def facts(p, opt):
    """What the model is shown: this plan's facts and nothing else. No customer has a name or a phone number here."""
    nr, late = p["no_replan"], p["kind"] == "late_part"
    happened = (f"reported missing at {clock(p['now_min'])}" if not late
                else f"ordered from {p.get('old_source_name')}, due {clock(p['old_arrives_min'])}; " + {
                    "cannot_supply": "that source cannot supply it", "no_answer": "that source has not answered"}.get(p.get("why"), "it is running late"))
    return {
        "repair_order": p["ro_id"], "vehicle": p["vehicle"], "job": p["description"], "promised": clock(p["promise_min"]),
        "part": p["part_name"], "what_happened": happened, "time_now": clock(p["now_min"]),
        "chosen_plan": {"goal": opt["title"], "source": opt["source_name"], "part_arrives": clock(opt["arrives_min"]), "cost_dollars": round(opt["cost"]),
                        "promises_missed": opt["missed_promises"], "late_minutes_in_all": opt["late_minutes"], "jobs_moved": opt["jobs_moved"],
                        "bay_blocked_minutes": opt["bay_blocked_min"], "proven_best_by_the_solver": opt["proven_best"],
                        "needs_the_manager_because": opt.get("needs_you", []), "the_bay": opt.get("bay_note")},
        "if_nobody_replans": {"source": nr["source_name"], "part_arrives": clock(nr["arrives_min"]), "promises_missed": nr["missed_promises"],
                              "late_minutes_in_all": nr["late_minutes"]},
        "sources": [{"name": s["name"], "has_the_part": bool(s.get("available")), "safe_to_use": bool(s.get("safe")), "cost_dollars": round(s.get("cost") or 0),
                     "part_would_arrive": clock(s["outcome"]["arrives_min"]) if s.get("outcome") else None,
                     "promises_missed": s["outcome"]["missed_promises"] if s.get("outcome") else None,
                     "late_minutes_in_all": s["outcome"]["late_minutes"] if s.get("outcome") else None,
                     "why_not_chosen": s.get("why_not")} for s in p.get("sources", [])],
        "jobs_moved": [{"repair_order": c["ro_id"], "job": c["description"],
                        "from": f"{c['before']['bay']} at {clock(c['before']['start_min'])} with {c['before']['technician']}",
                        "to": f"{c['after']['bay']} at {clock(c['after']['start_min'])} with {c['after']['technician']}"} for c in opt["changes"]],
        "customers_to_tell": [{"ro_id": o["ro_id"], "vehicle": o["vehicle"], "promised": clock(o["promise_min"]), "ready": clock(o["end_min"]),
                               "why": "waiting for this part" if o["ro_id"] == p["ro_id"] else "moved because of a delay on another repair"}
                              for o in who_to_tell(p, opt)],
    }


def _not_in_facts(text, shown):
    """The first clock time, repair order or number in the text that is not in the facts shown, or None."""
    for found, known in ((_TIME.findall(text), set(_TIME.findall(shown))), (_RO.findall(text), set(_RO.findall(shown)))):
        for item in found:
            if item not in known:
                return item

    def bare(s):
        return _RO.sub(" ", _TIME.sub(" ", s))
    known = {float(n) for n in _NUMBER.findall(bare(shown))}
    return next((n for n in _NUMBER.findall(bare(text)) if float(n) not in known), None)


def _check_reason(text, shown):
    """Why a model's reason cannot be used, or None."""
    if not isinstance(text, str) or not text.strip():
        return "the model gave no reason"
    if len(text) > REASON_MAX:
        return f"the model's reason is longer than {REASON_MAX} characters"
    unknown = _not_in_facts(text, shown)
    return f"the model's reason names {unknown}, which is not in the plan's facts" if unknown else None


def _check_message(text, customer, shown, source_names):
    """Why a model's message to this customer cannot be used, or None."""
    ro = customer["ro_id"]
    if not isinstance(text, str) or not text.strip():
        return f"the model gave no message for {ro}"
    if len(text) > MESSAGE_MAX:
        return f"the message for {ro} is longer than {MESSAGE_MAX} characters"
    if ro not in text:
        return f"the message for {ro} does not name its repair order"
    if clock(customer["end_min"]) not in text:
        return f"the message for {ro} does not give the new ready time"
    if "$" in text or re.search(r"\bdollars?\b", text, re.I):
        return f"the message for {ro} mentions money"
    other = next((r for r in _RO.findall(text) if r != ro), None)
    if other:
        return f"the message for {ro} names another repair order, {other}"
    named = next((n for n in source_names if n and n.lower() in text.lower()), None)
    if named:
        return f"the message for {ro} names the source, {named}"
    unknown = _not_in_facts(text, shown)
    return f"the message for {ro} names {unknown}, which is not in the plan's facts" if unknown else None


def write(p, opt, ask=None):
    """The reason and the customer messages for one plan: a model's where they pass the checks, the fixed wording otherwise."""
    out = fixed(p, opt)
    ask = ask if ask is not None else llm.reader()
    if ask is None:
        return out
    shown = json.dumps(facts(p, opt))
    answer = ask(SYSTEM, shown, SCHEMA)
    if not isinstance(answer, dict):
        out["fell_back_because"] = getattr(ask, "problem", None) or "the model gave no usable answer"
        return out
    by, problems = f"model: {ask.name}", []
    problem = _check_reason(answer.get("reason"), shown)
    if problem:
        problems.append(problem)
    else:
        out["reason"], out["reason_by"] = answer["reason"].strip(), by
    given = {}
    for m in answer.get("messages") if isinstance(answer.get("messages"), list) else []:
        if isinstance(m, dict) and isinstance(m.get("ro_id"), str):
            given.setdefault(m["ro_id"], m.get("text"))
    due = {o["ro_id"]: o for o in who_to_tell(p, opt)}
    sources = {s["name"] for s in p.get("sources", [])} | {p["no_replan"]["source_name"], p.get("old_source_name")}
    for message in out["messages"]:
        ro = message["ro_id"]
        problem = _check_message(given.get(ro), due[ro], shown, sources)
        if problem:
            problems.append(problem)
        else:
            message["text"], message["written_by"] = given[ro].strip(), by
    problems += [f"the model wrote a message for {ro}, who is not due one" for ro in given if ro not in due]
    out["fell_back_because"] = "; ".join(problems) or None
    return out


def written_by(messages):
    """Who wrote a set of messages, in a few words, for the log."""
    who = {m["written_by"] for m in messages}
    return FIXED if who <= {FIXED} else who.pop() if len(who) == 1 else "a model, with fixed wording where its text failed a check"
