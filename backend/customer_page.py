"""The customer's own page for their car (spec 156).

The service manager gives a customer a private link for one repair order, like a parcel-tracking
link. Whoever holds the link sees that car only: where it is in the day, when it was promised and
when it will honestly be ready, and what the shop has sent them. They can answer a delay, and say
yes or no to extra work the technician found. Nothing else in the shop is shown or can be changed
from it. The link is the only way in: there is no account, and nothing is sent by text or email.
"""
import json
import secrets

from . import customers, db, notices, repo

ASK, REPLY, ANSWER = notices.CUSTOMER_ASK, notices.CUSTOMER_REPLY, notices.CUSTOMER_ANSWER
TOMORROW_MIN = 1080  # a car collected tomorrow is promised at the end of the engine's horizon: today's plan no longer owes it
STAGES = {"not_started": "checked_in", "not_planned": "checked_in", "waiting_for_part": "waiting_for_part", "in_bay": "in_work", "ready": "ready"}
ANSWERS = {"fine": "is fine with the new time", "tomorrow": "will collect the car tomorrow", "call": "would like a call"}


class NotFound(Exception):
    """No car is behind this link."""


def link(conn, ro_id):
    """The private token for one repair order, made the first time it is asked for. Does not commit."""
    if conn.execute("SELECT 1 FROM repair_orders WHERE id = ?", (ro_id,)).fetchone() is None:
        raise LookupError(ro_id)
    row = conn.execute("SELECT token FROM customer_links WHERE ro_id = ?", (ro_id,)).fetchone()
    if row:
        return row["token"]
    token = secrets.token_urlsafe(16)
    conn.execute("INSERT INTO customer_links (token, ro_id) VALUES (?, ?)", (token, ro_id))
    return token


def _ro(conn, token):
    row = conn.execute("SELECT ro_id FROM customer_links WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise NotFound(token)
    return row["ro_id"]


def _first(name):
    return (name or "").split(" ")[0]


def view(conn, token):
    """Everything the customer sees: their car only (rules 2 to 5)."""
    ro = _ro(conn, token)
    car = next(c for c in customers.run(conn)["customers"] if c["ro_id"] == ro)
    order = next(o for o in repo.day(conn)["orders"] if o["id"] == ro)
    stage = STAGES[car["car"]]
    if stage == "checked_in" and any((p["request"] or {}).get("state") not in (None, "received") or p["shortfall"] for p in order["parts"]):
        stage = "waiting_for_part"  # its part is not here yet: that is what it waits for
    now = db.get_meta(conn, "now_min", 0)
    sent = [dict(r) for r in conn.execute("SELECT * FROM notices WHERE kind = ? AND ro_id = ? AND done_min IS NOT NULL ORDER BY id",
                                          (notices.CUSTOMER, ro))]
    said = [dict(r) for r in conn.execute("SELECT * FROM notices WHERE kind = ? AND ro_id = ? ORDER BY id", (REPLY, ro))]
    last_sent = sent[-1]["done_min"] if sent else None
    answered = any(r["created_min"] >= last_sent and r["written_by"] in ANSWERS for r in said) if last_sent is not None else True
    asks = [{"id": r["id"], "text": r["text"], "at_min": r["created_min"], "answer": r["written_by"]}
            for r in conn.execute("SELECT * FROM notices WHERE kind = ? AND ro_id = ? AND closed_because IS NULL ORDER BY id", (ASK, ro))]
    home = conn.execute("SELECT name FROM stores WHERE is_home = 1").fetchone()["name"]
    return {
        "shop": home, "customer": _first(car["customer"]), "vehicle": car["vehicle"], "ro_id": ro, "job": car["description"],
        "stage": stage, "now_min": now, "promise_min": car["promise_min"], "ready_min": car["ready_min"],
        "tomorrow": car["promise_min"] >= TOMORROW_MIN,
        "messages": [{"at_min": m["done_min"], "text": m["text"]} for m in sent],
        "can_answer_delay": last_sent is not None and not answered and car["car"] != "ready",
        "replies": [{"at_min": r["created_min"], "answer": r["written_by"]} for r in said],
        "asks": asks,
    }


def _order(conn, ro):
    return conn.execute("SELECT o.*, a.tech_id FROM repair_orders o JOIN assignments a ON a.ro_id = o.id WHERE o.id = ?", (ro,)).fetchone()


def reply(conn, token, answer):
    """The customer answers a delay (rule 4). Raises ValueError when there is nothing to answer. Does not commit."""
    if answer not in ANSWERS:
        raise ValueError("Pick one of the answers.")
    ro = _ro(conn, token)
    if not view(conn, token)["can_answer_delay"]:
        raise ValueError("There is nothing to answer just now.")
    now, order = db.get_meta(conn, "now_min", 0), _order(conn, ro)
    name = _first(order["customer"])
    if answer == "tomorrow":  # the car is no longer owed today: the plan can use its time for others
        conn.execute("UPDATE repair_orders SET promise_min = ? WHERE id = ?", (TOMORROW_MIN, ro))
        db.bump_plan_version(conn)
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'customer_replied', ?)",
                          (now, json.dumps({"ro_id": ro, "answer": answer, "by": order["customer"]})))
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, NULL, ?, ?, ?)",
                 (now, logged.lastrowid, REPLY, ro, f"{order['customer']} · {ro}", f"{name} {ANSWERS[answer]}.", answer))


def ask(conn, flag_id, by):
    """The service manager passes a technician's "more work" or "customer's OK" on to the customer (rule 5). Does not commit."""
    row = conn.execute("SELECT * FROM notices WHERE id = ?", (flag_id,)).fetchone()
    if row is None or row["kind"] != notices.FLAG or row["written_by"] not in ("more_work", "customer_ok"):
        raise ValueError("Only extra work or a question for the customer can be passed on.")
    if row["closed_because"] is not None:
        raise ValueError("That update was withdrawn or replaced.")
    now = db.get_meta(conn, "now_min", 0)
    said = json.loads(conn.execute("SELECT detail FROM audit_log WHERE id = ?", (row["log_id"],)).fetchone()["detail"]).get("text", "")
    what = said.split(": ", 1)[1] if ": " in said else ""
    order = _order(conn, row["ro_id"])
    text = (f"Your technician found more work on your {order['vehicle']}" if row["written_by"] == "more_work"
            else f"Your technician needs your OK before going on with your {order['vehicle']}") + (f": {what}" if what else ".")
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'customer_asked', ?)",
                          (now, json.dumps({"ro_id": row["ro_id"], "text": text, "by": by})))
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text) VALUES (?, ?, ?, ?, NULL, ?, ?)",
                 (now, logged.lastrowid, ASK, row["ro_id"], f"{order['customer']} · {row['ro_id']}", text))
    if row["done_min"] is None:
        conn.execute("UPDATE notices SET done_min = ? WHERE id = ?", (now, flag_id))


def decide(conn, token, ask_id, yes):
    """The customer says yes or no to what they were asked (rule 5). Its technician and the service manager hear the answer.
    Raises ValueError when it cannot be answered. Does not commit."""
    ro = _ro(conn, token)
    row = conn.execute("SELECT * FROM notices WHERE id = ? AND kind = ? AND ro_id = ?", (ask_id, ASK, ro)).fetchone()
    if row is None or row["closed_because"] is not None:
        raise ValueError("There is no such question for this car.")
    if row["done_min"] is not None:
        raise ValueError("This was already answered.")
    now, order = db.get_meta(conn, "now_min", 0), _order(conn, ro)
    answer = "yes" if yes else "no"
    conn.execute("UPDATE notices SET done_min = ?, written_by = ? WHERE id = ?", (now, answer, ask_id))
    logged = conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, 'customer_answered', ?)",
                          (now, json.dumps({"ro_id": ro, "answer": answer, "question": row["text"], "by": order["customer"],
                                            "technician": order["tech_id"]})))
    name = _first(order["customer"])
    said = f"{name} said {'yes' if yes else 'no'} on {ro}: {row['text']}"
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (now, logged.lastrowid, ANSWER, ro, order["tech_id"], f"{ro} · customer said {answer}", said, answer))
    conn.execute("INSERT INTO notices (created_min, log_id, kind, ro_id, who, title, text, written_by) VALUES (?, ?, ?, ?, NULL, ?, ?, ?)",
                 (now, logged.lastrowid, REPLY, ro, f"{order['customer']} · {ro}", said, answer))
