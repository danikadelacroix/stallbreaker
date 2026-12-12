"""The people a plan changes are told (spec 125).

An approved plan moves other people's work. Each technician whose job it moves gets a notice to
see, and each customer it makes late becomes the service manager's to tell. A notice stays open
until its person says they have seen it, or the customer was told, or a newer plan replaces it.
Nothing here changes a plan, and nothing is sent to anyone outside the shop.
"""
from .repo import clock

import json

TECHNICIAN, CUSTOMER = "plan_changed", "tell_customer"
NOTE = "note"  # a technician's own words for the service manager (spec 140)
CANCEL = "cancel_order"  # the request with a source a plan moved away from, for the parts counter to cancel (spec 141)
FLAG = "flag"  # one of four things a technician says about a job with one tap (spec 145)
PART_HERE = "part_here"  # the part a job waited on is in: its technician is told when they can start (spec 151)
RESTOCK = "restock"  # a sister store lent a part: its replacement is the parts counter's to order (spec 151)
CUSTOMER_ASK = "customer_ask"  # extra work or a question the customer answers on their own page (spec 156)
CUSTOMER_REPLY = "customer_reply"  # what a customer said, for the service manager to see
CUSTOMER_ANSWER = "customer_answer"  # the customer's yes or no, for the job's technician
FOR = {CUSTOMER_REPLY: "manager", CUSTOMER_ANSWER: "technician", CUSTOMER_ASK: "customer", TECHNICIAN: "technician", CUSTOMER: "manager", NOTE: "manager", CANCEL: "parts", FLAG: "manager", RESTOCK: "parts", PART_HERE: "technician"}  # whose each kind of notice is to mark
FLAGS = ("help", "customer_ok", "more_work", "over")  # in the order the service manager is shown them
OVER_MINUTES = (15, 30, 60)
UNDO_MIN = 5  # how long a notice marked by mistake can be opened again (spec 145 rule 4)


def _lower(name):
    return name[:1].lower() + name[1:]


def for_changes(changes, stalled):
    """The notices a plan owes the technicians, from the jobs it moved. `stalled` describes the job that was waiting on the part
    (its part, source, arrival time and new slot), or is None. A pure function: it reads nothing and saves nothing."""
    out, covered = [], False
    for c in changes:
        b, a, ro, job = c["before"], c["after"], c["ro_id"], _lower(c["description"])
        is_stalled = stalled is not None and ro == stalled["ro_id"]
        covered = covered or is_stalled
        part = (stalled.get("note") or f" The {_lower(stalled['part_name'])} arrives {clock(stalled['arrives_min'])} from {stalled['source_name']}.") \
            if is_stalled else ""
        slot = f"{a['bay']} at {clock(a['start_min'])}"
        if b["technician"] != a["technician"]:  # the job changes hands: both are told (rule 2)
            out.append({"who": a["technician"], "ro_id": ro, "title": f"{ro} · now yours, {slot}",
                        "text": f"{ro} {job} is now yours: {slot}. It was {b['technician']}'s.{part}"})
            if b["technician"]:
                out.append({"who": b["technician"], "ro_id": ro, "title": f"{ro} · no longer yours",
                            "text": f"{ro} {job} is no longer yours: it goes to {a['technician']}, {slot}."})
            continue
        if b["bay"] != a["bay"]:
            where = f"moves from {b['bay']} at {clock(b['start_min'])} to {slot}"
        elif b["start_min"] != a["start_min"]:
            where = (f"waits in {a['bay']}: work goes on at {clock(a['start_min'])}" if is_stalled and stalled.get("in_progress")
                     else f"stays in {a['bay']} and now starts {clock(a['start_min'])}, not {clock(b['start_min'])}")
        elif is_stalled:
            where = f"keeps {slot}"
        else:
            continue  # nothing this technician has to do differently
        out.append({"who": a["technician"], "ro_id": ro, "title": f"{ro} · {slot}", "text": f"{ro} {job} {where}.{part}"})
    if stalled is not None and not covered:  # the stalled job's technician is always told, for the part (rule 3)
        j, ro = stalled["job"], stalled["ro_id"]
        slot = f"{j['bay']} at {clock(j['start_min'])}"
        where = f"waits in {j['bay']}: work goes on at {clock(j['start_min'])}" if stalled.get("in_progress") else f"keeps {slot}"
        out.append({"who": j["technician"], "ro_id": ro, "title": f"{ro} · {slot}",
                    "text": f"{ro} {_lower(stalled['description'])} {where}. "
                            f"The {_lower(stalled['part_name'])} arrives {clock(stalled['arrives_min'])} from {stalled['source_name']}."})
    return out


def _replace_open(conn, kind, ro_id, who):
    """A newer plan for the same job: what was not seen, or not told, is closed and the newest takes its place (rule 8)."""
    conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind = ? AND ro_id = ? AND who IS ? AND done_min IS NULL AND closed_because IS NULL",
                 (kind, ro_id, who))
    if kind == TECHNICIAN:  # a new time for the job says everything "your part is here" said
        conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind = ? AND ro_id = ? AND done_min IS NULL AND closed_because IS NULL",
                     (PART_HERE, ro_id))


def after_approval(conn, log_id, now, p, opt, said):
    """Record what an approved plan asks of people. `said` is the words that were on the card (spec 103). Does not commit."""
    stalled = {"ro_id": p["ro_id"], "description": p["description"], "part_name": p["part_name"], "in_progress": p.get("in_progress"),
               "source_name": opt["source_name"], "arrives_min": opt["arrives_min"], "job": opt["stalled_job"]}
    for n in for_changes(opt["changes"], stalled):
        _replace_open(conn, TECHNICIAN, n["ro_id"], n["who"])
        conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (now, log_id, TECHNICIAN, n["ro_id"], n["who"], n["title"], n["text"]))
    for m in said["messages"]:
        _replace_open(conn, CUSTOMER, m["ro_id"], None)
        conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, NULL, ?, ?, ?)",
                     (now, log_id, CUSTOMER, m["ro_id"], f"{m['ro_id']} · {m.get('vehicle') or 'the customer'}", m["text"], m["written_by"]))


def after_receipt(conn, log_id, now, changes, stalled, messages):
    """A part came in after its job was due to start and the job moved (spec 127 rule 8). The technicians it moves see the
    new time, in place of what they have not seen yet, and each customer now later than before is the manager's to tell
    again, in fixed wording. Does not commit."""
    for n in for_changes(changes, stalled):
        _replace_open(conn, TECHNICIAN, n["ro_id"], n["who"])
        conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (now, log_id, TECHNICIAN, n["ro_id"], n["who"], n["title"], n["text"]))
    for m in messages:
        _replace_open(conn, CUSTOMER, m["ro_id"], None)
        conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, NULL, ?, ?, ?)",
                     (now, log_id, CUSTOMER, m["ro_id"], f"{m['ro_id']} · {m['vehicle']}", m["text"], m["written_by"]))


def told_or_waiting(conn, ro_id):
    """What the job's customer has heard about a late car: 'told', 'waiting' (a message not given yet), or None."""
    row = conn.execute("SELECT done_min FROM notices WHERE kind = ? AND ro_id = ? AND closed_because IS NULL ORDER BY id DESC LIMIT 1",
                       (CUSTOMER, ro_id)).fetchone()
    return None if row is None else "waiting" if row["done_min"] is None else "told"


def nothing_to_tell(conn, ro_id):
    """The car is ready by its promise again: a message not given yet is closed (spec 146 rule 11). Does not commit."""
    _replace_open(conn, CUSTOMER, ro_id, None)


def note(conn, now, sender, name, text, ro_id):
    """A technician's note for the service manager, as written (spec 140 rules 1 to 4). `ro_id` is the job it can only
    mean, or None. Returns the notice's id. Does not commit."""
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'note_sent', ?)",
                          (now, json.dumps({"ro_id": ro_id, "technician": sender, "by": name, "text": text})))
    made = conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (now, logged.lastrowid, NOTE, ro_id or "", sender, f"{name} · {ro_id}" if ro_id else name, text))
    return made.lastrowid


def _span(minutes):
    return f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "") if minutes >= 60 else f"{minutes} min"


def flag(conn, now, sender, name, order, what, minutes=None, text=""):
    """One of the four things a technician says about their job with one tap (spec 145 rules 6 to 8). The same thing
    said again for the same job takes the place of the one not yet seen. Returns the notice's id. Does not commit."""
    ro, job = order["id"], _lower(order["description"])
    said = {"help": f"{name} needs help on {ro}, {job}, in {order['bay']}.",
            "over": f"{ro} {job} is running about {_span(minutes or 0)} over, says {name}.",
            "more_work": f"{name} found more work on {ro}, {job}" + (f": {text}" if text else "."),
            "customer_ok": f"{ro} {job} needs the customer's OK before {name} goes on" + (f": {text}" if text else ".")}[what]
    conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind = ? AND ro_id = ? AND who = ? AND written_by = ? "
                 "AND done_min IS NULL AND closed_because IS NULL", (FLAG, ro, sender, what))
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'flag_sent', ?)",
                          (now, json.dumps({"ro_id": ro, "technician": sender, "by": name, "what": what, "minutes": minutes, "text": said})))
    made = conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (now, logged.lastrowid, FLAG, ro, sender, f"{name} · {ro}", said, what))  # written_by holds which of the four
    return made.lastrowid


def withdraw_flag(conn, row, now, by):
    """Close an unseen flag and record its withdrawal. Does not commit."""
    if row["closed_because"] == "withdrawn":
        return False
    if row["done_min"] is not None or row["closed_because"] is not None:
        raise ValueError("That update has already been seen or replaced.")
    if now - row["created_min"] > UNDO_MIN:
        raise ValueError(f"An update can be taken back for {UNDO_MIN} minutes after it was sent.")
    conn.execute("UPDATE notices SET closed_because = 'withdrawn' WHERE id = ?", (row["id"],))
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'flag_withdrawn', ?)",
                 (now, json.dumps({"ro_id": row["ro_id"], "by": by, "what": row["written_by"]})))
    return True


def undo(conn, notice_id, now):
    """Open again a notice that was marked by mistake (spec 145 rule 4). Raises LookupError for one that does not exist and
    ValueError, with the reason, for one that cannot be opened again. Does not commit."""
    row = conn.execute("SELECT * FROM notices WHERE id = ?", (notice_id,)).fetchone()
    if row is None:
        raise LookupError(notice_id)
    if row["done_min"] is None or row["closed_because"] is not None:
        raise ValueError("That is not marked. There is nothing to take back.")
    if now - row["done_min"] > UNDO_MIN:
        raise ValueError(f"That was marked at {clock(row['done_min'])}. It can be taken back for {UNDO_MIN} minutes.")
    conn.execute("UPDATE notices SET done_min = NULL WHERE id = ?", (notice_id,))


def cancel_old(conn, log_id, now, ro_id, part_name, old_source, new_source):
    """A plan moved a part to another source: cancelling the old request waits on the parts counter. Does not commit."""
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, NULL, ?, ?)",
                 (now, log_id, CANCEL, ro_id, f"{ro_id} · {part_name}",
                  f"Cancel the request with {old_source}: the {_lower(part_name)} for {ro_id} now comes from {new_source}."))


def part_here(conn, log_id, now, ro_id, part_name):
    """The part came in and the job kept its time: its technician is told, with when they can start (spec 151). Does not commit."""
    job = conn.execute("SELECT a.start_min, a.tech_id, b.name AS bay FROM assignments a JOIN bays b ON b.id = a.bay_id WHERE a.ro_id = ?", (ro_id,)).fetchone()
    if job is None:
        return
    when = (f"It starts at {clock(job['start_min'])} in {job['bay']}, unless the service manager moves it up." if job["start_min"] > now
            else f"You can work on it now in {job['bay']}.")
    # One card, not two: a "your plan changed" not yet seen for this job is covered by this, which says the time and the bay.
    conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind IN (?, ?) AND ro_id = ? AND done_min IS NULL AND closed_because IS NULL",
                 (TECHNICIAN, PART_HERE, ro_id))
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (now, log_id, PART_HERE, ro_id, job["tech_id"], f"{ro_id} · {part_name}", f"The {_lower(part_name)} for {ro_id} is here. {when}"))


def restock(conn, log_id, now, ro_id, part_name, store_name):
    """A sister store lent a part: the lending risk counts on its replacement being ordered the same day (spec 151).
    Ordering it waits on the parts counter. Does not commit."""
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, NULL, ?, ?)",
                 (now, log_id, RESTOCK, ro_id, f"{store_name} · {part_name}",
                  f"Order a replacement {_lower(part_name)} for {store_name}: it lent one for {ro_id}."))


def close_restock(conn, ro_id):
    """The plan no longer takes the part from the store that was to lend it. Does not commit."""
    conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind = ? AND ro_id = ? AND done_min IS NULL AND closed_because IS NULL", (RESTOCK, ro_id))


def job_done(conn, ro_id):
    """The job is finished: a new time or "your part is here" nobody ticked says nothing any more (spec 153 rule 7). Does not commit."""
    conn.execute("UPDATE notices SET closed_because = 'replaced' WHERE kind IN (?, ?, ?) AND ro_id = ? AND done_min IS NULL AND closed_because IS NULL",
                 (TECHNICIAN, PART_HERE, CUSTOMER, ro_id))


def waiting(conn):
    """Every notice still waiting on someone, oldest first."""
    return [dict(r) for r in conn.execute("SELECT * FROM notices WHERE done_min IS NULL AND closed_because IS NULL ORDER BY id")]


def done(conn, notice_id, now):
    """A technician has seen it, or the customer was told. Twice changes nothing. Raises LookupError for a notice that does not exist."""
    row = conn.execute("SELECT * FROM notices WHERE id = ?", (notice_id,)).fetchone()
    if row is None:
        raise LookupError(notice_id)
    if row["done_min"] is None and row["closed_because"] is None:
        conn.execute("UPDATE notices SET done_min = ? WHERE id = ?", (now, notice_id))
        conn.commit()


def by_decision(conn):
    """For the decision log: what each approved plan asked of people, and whether it happened."""
    out = {}
    for r in conn.execute("SELECT * FROM notices ORDER BY id"):
        out.setdefault(r["log_id"], []).append({"kind": r["kind"], "ro_id": r["ro_id"], "who": r["who"], "done_min": r["done_min"],
                                                "closed_because": r["closed_because"]})
    return out
