"""What happened today, for the person signed in (spec 134).

Read from the day's log and from the notices that approved plans left for technicians. Each
person is told what concerns them, newest first, with the page it is about. Nothing here changes
the day: whether a line was seen is kept by the browser.
"""
import json

from . import db, notices
from .repo import clock

ROLES = ("manager", "technician", "parts")
DECISIONS = ("stall_resolved", "part_late_replanned", "source_switched")


def _lower(name):
    return name[:1].lower() + name[1:]


def _many(n, one, several=None):
    return f"{n} {one if n == 1 else several or one + 's'}"


def _listed(names):
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _morning(role, d, my_jobs):
    if role == "technician":
        mine = "no jobs today" if my_jobs == 0 else _many(my_jobs, "job")
        return "morning_plan", None, f"Today's plan is ready. You have {mine}.", "jobs"
    if role == "parts":
        return "morning_plan", None, f"Today's plan is ready: {_many(d['orders'], 'repair order')}.", "parts"
    missed = d.get("missed_promises") or 0
    # What the plan holds, not how the day will go: a job still short of a part is planned on time too (spec 147 rule 5).
    # Only what the plan itself gives up is said: how the day goes is on Today, and the two must not disagree (spec 153 rule 13).
    kept = f", {_many(missed, 'promise')} missed in the plan" if missed else ""
    return "morning_plan", None, f"Today's plan is ready: {_many(d['orders'], 'repair order')}{kept}.", "today"


def _decision(role, kind, d):
    ro, part, source, due = d["ro_id"], _lower(d["part"]), d["source"], clock(d["arrives_min"])
    if kind == "stall_resolved" and d.get("decided_by") == "agent":  # nothing was traded off, so StallBreaker went ahead (spec 155 rule 5)
        return "agent_acted", ro, f"StallBreaker ordered the {part} for {ro} from {source}, due {due}. Nothing else changed.", "activity" if role == "manager" else "parts"
    if kind == "stall_resolved" and d.get("decided_by") == "parts":
        return "order_placed", ro, f"The parts counter confirmed the {part} for {ro} with {source}, due {due}.", "activity" if role == "manager" else "parts"
    if role == "manager":
        moved = len(d.get("jobs_moved") or [])
        if kind == "stall_resolved":
            text = f"Plan approved for {ro}: the {part} comes from {source}, due {due}." + (f" {_many(moved, 'job')} moved." if moved else "")
        elif kind == "part_late_replanned":
            text = f"New plan approved for {ro}: the {part} from {source} is now due {due}."
        else:
            text = f"New plan approved for {ro}: the {part} now comes from {source}, not {d.get('old_source')}, due {due}."
        return "plan_approved", ro, text, "activity"
    if kind == "stall_resolved":
        return "order_placed", ro, f"The {part} for {ro} was requested from {source}, due {due}.", "parts"
    if kind == "part_late_replanned":
        return "order_moved", ro, f"The {part} for {ro} is now due {due} from {source}.", "parts"
    return "order_moved", ro, f"The {part} for {ro} now comes from {source}, not {d.get('old_source')}, due {due}.", "parts"


def _line(role, technician, kind, d, owner, my_jobs, me=None):
    """One log entry as this person is told it: (kind, repair order, words, page), or None when it is not theirs to hear."""
    if kind == "morning_plan":
        return _morning(role, d, my_jobs)
    if kind == "shortage_reported" and role != "technician":  # the technician said it; the others are told (rule 6)
        whose = f"{d['technician']}'s " if d.get("technician") else ""
        return kind, d["ro_id"], f"The {_lower(d['part'])} for {whose}{d['ro_id']} was reported missing.", "schedule" if role == "manager" else "parts"
    if kind == "note_sent" and role == "manager":  # a technician's own words (spec 140)
        about = f", about {d['ro_id']}" if d.get("ro_id") else ""
        return "note", d.get("ro_id"), f"Note from {d['by']}{about}: {d['text']}", "schedule"
    if kind == "flag_sent" and role == "manager":  # one of four things said about a job with one tap (spec 145)
        return "flag", d["ro_id"], d["text"], "schedule"
    if kind == "flag_withdrawn" and role == "manager":
        return kind, d["ro_id"], f"{d['by']} withdrew a technician update for {d['ro_id']}.", "activity"
    if kind == "photo_added" and role == "manager":
        return "photo", d["ro_id"], f"{d['by']} added a photo to {d['ro_id']}.", "schedule"
    if kind == "order_added":  # a repair order added during the day (spec 142 rule 10)
        ro = d["ro_id"]
        if role == "technician" and d["technician"] == technician:  # whoever it was given to; a later plan tells its own changes
            return kind, ro, f"New job for you: {ro}, {_lower(d['description'])} on the {d['vehicle']}. {d['bay']} at {clock(d['start_min'])}.", "jobs"
        if role == "parts" and d.get("short"):
            names = _listed([_lower(p["name"]) for p in d["short"]])
            return kind, ro, f"{ro} was added and needs the {names}, which the shelf does not have for it.", "parts"
        return None
    if kind == "parts_ordered_ahead" and role != "technician":
        orders = d.get("orders") or []
        ros = sorted({o["ro_id"] for o in orders})
        cost = f", ${d['total_cost']:.0f} in all" if role == "manager" and d.get("total_cost") is not None else ""
        were = "part was" if len(orders) == 1 else "parts were"
        who = "StallBreaker ordered " if d.get("by") == "StallBreaker" else ""  # spec 155 rule 5
        said = (f"{who}{_many(len(orders), 'part')} ahead for {_listed(ros)}{cost}." if who
                else f"{len(orders)} {were} ordered ahead for {_listed(ros)}{cost}.")
        return kind, ros[0] if len(ros) == 1 else None, said, "activity" if role == "manager" else "parts"
    if kind in DECISIONS and role != "technician":  # a technician hears of a plan through their own notice
        return _decision(role, kind, d)
    if kind == "request_answered":
        ro, part = d["ro_id"], _lower(d["part"])
        if d["answer"] == "confirmed" and role == "manager":
            return "part_confirmed", ro, f"{d['source']} confirmed the {part} for {ro}, due {clock(d['arrives_min'])}.", "today"
        if d["answer"] == "received" and (role == "manager" or (role == "technician" and owner.get(ro) == technician)):
            return "part_received", ro, f"The {part} for {ro} is here.", "schedule" if role == "manager" else "jobs"
        if d["answer"] == "received" and role == "parts" and d.get("by") and d["by"] != me:  # somebody else took it in (spec 141 rule 9)
            return "part_received", ro, f"The {part} for {ro} is here, said {d['by']}.", "parts"
    if kind == "moved_up" and role == "manager":  # a part came early and its job was moved up (spec 146)
        ro = d["ro_id"]
        return kind, ro, f"{ro} moved up to {clock(d['start_min'])} in {d['bay']}: the {_lower(d['part'])} came in early. Ready {clock(d['end_min'])}.", "schedule"
    if kind == "source_news" and role != "technician":  # a source said, by itself, what the plan cannot absorb (spec 154 rule 7)
        ro, part = d["ro_id"], _lower(d["part"])
        said = f"cannot supply the {part}" if d["why"] == "cannot_supply" else f"now says {clock(d['arrives_min'])} for the {part}"
        return "part_late", ro, f"{d['source']} {said} for {ro}.", "today" if role == "manager" else "parts"
    if kind == "ran_over_retimed" and role == "manager":  # spec 155 rule 3
        ro, moved = d["ro_id"], len(d.get("jobs_moved") or [])
        return "ran_over", ro, (f"{ro} runs {d['minutes']} minutes over, now ready {clock(d['ends_min'])}. "
                                + (f"StallBreaker moved {_many(moved, 'job')} behind it." if moved else "Nothing behind it had to move.")), "schedule"
    if kind == "customer_replied" and role == "manager":  # spec 156 rule 4
        said = {"fine": "is fine with the new time", "tomorrow": "will collect it tomorrow", "call": "would like a call"}[d["answer"]]
        return "customer", d["ro_id"], f"{d['by']} {said} ({d['ro_id']}).", "customers"
    if kind == "customer_answered" and (role == "manager" or (role == "technician" and d.get("technician") == technician)):
        return "customer", d["ro_id"], f"{d['by']} said {d['answer']} on {d['ro_id']}.", "jobs" if role == "technician" else "customers"
    if kind == "agent_undone" and role == "manager":
        return kind, None, f"{d['by']} undid: {d['what']}", "activity"
    if kind == "part_late_plan_holds" and role == "manager":
        ro = d["ro_id"]
        return "part_late", ro, f"The {_lower(d['part'])} for {ro} is now due {clock(d['arrives_min'])}, not {clock(d['old_arrives_min'])}. The plan holds.", "today"
    return None


def read(conn, role, technician=None):
    """The person's list, newest first. Raises LookupError for a technician who is not on this day."""
    owner = {r["ro_id"]: r["tech_id"] for r in conn.execute("SELECT ro_id, tech_id FROM assignments")}
    changes = {}
    if role == "technician":
        if technician is None or conn.execute("SELECT 1 FROM technicians WHERE id = ?", (technician,)).fetchone() is None:
            raise LookupError(technician)
        for n in conn.execute("SELECT * FROM notices WHERE kind = ? AND who = ? ORDER BY id", (notices.TECHNICIAN, technician)):  # not part_here: the log line says it
            changes.setdefault(n["log_id"], []).append(n)
    my_jobs = sum(tech == technician for tech in owner.values())
    lead = conn.execute("SELECT name FROM staff WHERE role = ?", (role,)).fetchone()
    me = lead["name"] if lead else None  # the name the log keeps for this role's own actions
    items = []
    for row in conn.execute("SELECT * FROM audit_log ORDER BY id"):
        line = _line(role, technician, row["kind"], json.loads(row["detail"]), owner, my_jobs, me)
        if line:
            kind, ro_id, text, page = line
            items.append({"id": f"log-{row['id']}", "at_min": row["at_min"], "kind": kind, "ro_id": ro_id, "text": text, "page": page})
        for n in changes.get(row["id"], []):  # what that plan changed for this technician (spec 125)
            items.append({"id": f"notice-{n['id']}", "at_min": n["created_min"], "kind": "plan_changed", "ro_id": n["ro_id"], "text": n["text"], "page": "jobs"})
    items.reverse()
    return {"epoch": db.get_meta(conn, "epoch", 0), "items": items}
