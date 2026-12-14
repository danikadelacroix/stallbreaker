"""The shop's clock runs by itself, and the sources answer by themselves (spec 154).

A running clock is kept as where it started on the shop's clock, when that was in real time, and
how fast it goes. Nothing runs in the background: whoever looks at the day next brings it up to the
time the clock has reached, and what the sources would have done meanwhile happens then, in the
order it would have happened. A source confirms a request soon after it is placed and the part
arrives at its time. A sister store is always on time. An outside supplier sometimes says at
confirmation that it will be later, or that it cannot supply. Which ones do is a fixed draw for
the day, the job and the part, so the same day plays out the same way every time.
"""
import hashlib
import json
import time

from . import claims, db, stalls

SPEEDS = (1, 10, 30)  # shop minutes for each real minute
CLOSING_MIN = 600  # 18:00: the clock stops there
CONFIRM_AFTER_MIN = 5  # a source confirms a request this long after it was placed
LATE_SHARE, NO_SHARE = 0.20, 0.05  # of outside suppliers' requests: said to be later, said to be unavailable
MAX_EVENTS = 200  # what one look at the day may apply at most; the rest waits for the next look
_now = time.time  # real time in seconds; the tests replace it


def state(conn):
    """Whether the clock runs, and how fast, for the screens."""
    run = db.get_meta(conn, "clock_run")
    return {"running": bool(run), "speed": (run or {}).get("speed") or db.get_meta(conn, "clock_speed", 1)}


def start(conn, speed=None):
    """Run the clock from the shop time it shows now. Does not commit."""
    speed = speed or state(conn)["speed"]
    db.set_meta(conn, "clock_speed", speed, commit=False)
    db.set_meta(conn, "clock_run", {"from_min": db.get_meta(conn, "now_min", 0), "at": _now(), "speed": speed}, commit=False)


def stop(conn):
    """Hold the clock where it is. Does not commit."""
    db.set_meta(conn, "clock_run", None, commit=False)


def moved_by_hand(conn):
    """The clock was set by hand: a running clock carries on from the new time. Does not commit."""
    if db.get_meta(conn, "clock_run"):
        start(conn)


def reached(run, real):
    """The shop minute a running clock has reached at this real time."""
    return min(CLOSING_MIN, run["from_min"] + int((real - run["at"]) * run["speed"] / 60))


def pass_time(conn):
    """Let the shop's time run on to where its clock is (rule 4): up to the clock's time, but not past the next thing a
    source is due to do, which a tick applies and saves. Any server copy can do this from the clock the day was saved
    with, so time alone is never saved. Returns whether the time moved. Does not commit."""
    run = db.get_meta(conn, "clock_run")
    if not run or run.get("at") is None:
        return False
    now, target = db.get_meta(conn, "now_min", 0), reached(run, _now())
    due = _pending(conn, target)
    if due:
        target = min(target, max(now, due[0][0]))
    if target <= now:
        return False
    db.set_meta(conn, "now_min", target, commit=False)
    return True


def tick(conn):
    """Bring the day up to the time the clock has reached. Returns two things: whether anything changed, and whether it
    is worth saving, which time passing alone is not (rule 4). Does not commit."""
    run = db.get_meta(conn, "clock_run")
    if not run:
        return False, False
    real, now = _now(), db.get_meta(conn, "now_min", 0)
    if run.get("at") is None:  # a new day runs from the first time anyone looks at it (rule 2)
        db.set_meta(conn, "clock_run", {**run, "from_min": now, "at": real}, commit=False)
        return True, True
    target = reached(run, real)
    happened, all_of_it = happen(conn, target)
    if all_of_it and target > db.get_meta(conn, "now_min", 0):
        db.set_meta(conn, "now_min", target, commit=False)
    closed = all_of_it and target >= CLOSING_MIN
    if closed:
        stop(conn)
    # With more to happen than one look takes, the clock stays at the last of it and the next look goes on.
    return bool(happened or closed or db.get_meta(conn, "now_min", 0) != now), bool(happened or closed)


def _draw(conn, row):
    """The fixed draw for an outside supplier's request: what it will say, and how much later, if later."""
    key = f"{db.get_meta(conn, 'seed', 0)}:{row['ro_id']}:{row['part_id']}:{row['source_id']}"
    h = hashlib.sha256(key.encode()).digest()
    x = int.from_bytes(h[:4], "big") / 2**32
    if x < NO_SHARE:
        return "cannot_supply", None
    if x < NO_SHARE + LATE_SHARE:
        return "new_time", 30 + 15 * (h[4] % 4)
    return "on_time", None


def _due(conn, until):
    """What the sources would have done by `until` and has not happened yet, earliest first."""
    stores = {r["id"] for r in conn.execute("SELECT id FROM stores WHERE is_home = 0")}
    said, given = claims.said(conn), set(db.get_meta(conn, "news_given", []))
    out = []
    for r in conn.execute("SELECT * FROM sourced WHERE state != 'received'"):
        key = (r["ro_id"], r["part_id"])
        news = said.get(key)
        if r["state"] == "requested" and not news:
            fate, later = ("on_time", None) if r["source_id"] in stores or r["request_id"] in given else _draw(conn, r)
            at = r["requested_min"] + CONFIRM_AFTER_MIN
            out.append((at, 0, "news" if fate != "on_time" else "confirm", r, fate, later))
        if news and news["why"] == "cannot_supply":
            continue  # it will not come
        arrives = news["arrives_min"] if news and news["why"] == "new_time" else r["arrives_min"]
        out.append((arrives, 1, "arrive", r, None, None))
    return sorted((e for e in out if e[0] <= until), key=lambda e: (e[0], e[1], e[3]["ro_id"], e[3]["part_id"]))


def _log(conn, kind, detail):
    conn.execute("INSERT INTO audit_log (at_min, kind, detail) VALUES (?, ?, ?)", (db.get_meta(conn, "now_min", 0), kind, json.dumps(detail)))


def _apply(conn, event):
    at, _, what, r, fate, later = event
    key, name = (r["ro_id"], r["part_id"]), r["source_name"]
    if what == "confirm":
        stalls.answer(conn, *key, "confirmed", r["request_id"], r["revision"], by=name)
    elif what == "arrive":
        stalls.answer(conn, *key, "received", r["request_id"], r["revision"], by=name)
    else:
        given = db.get_meta(conn, "news_given", [])
        db.set_meta(conn, "news_given", given + [r["request_id"]], commit=False)  # each request has news at most once (rule 8)
        part = conn.execute("SELECT name FROM parts WHERE id = ?", (r["part_id"],)).fetchone()["name"]
        if fate == "new_time":
            new = r["arrives_min"] + later
            if stalls.check_late(conn, *key, new, r["request_id"], r["revision"])["holds"]:
                stalls.confirm_late(conn, *key, new, r["request_id"], r["revision"], by=name)  # the plan absorbs it (rule 7)
                return
        conn.execute("INSERT OR REPLACE INTO source_said (ro_id, part_id, request_id, why, arrives_min, at_min) VALUES (?, ?, ?, ?, ?, ?)",
                     (*key, r["request_id"], fate, r["arrives_min"] + later if later else None, at))
        _log(conn, "source_news", {"ro_id": r["ro_id"], "part": part, "source": name, "why": fate,
                                   "old_arrives_min": r["arrives_min"], "arrives_min": r["arrives_min"] + later if later else None, "by": name})


def _mark(event):
    return f"{event[2]}:{event[3]['request_id']}:{event[3]['revision']}"


def _pending(conn, until):
    """What is due by `until`, earliest first, without what the day could not take."""
    skipped = set(db.get_meta(conn, "world_skipped", []))
    return [e for e in _due(conn, until) if _mark(e) not in skipped]


def happen(conn, until):
    """Apply, in time order, what the sources would have done by `until` (rules 7 to 11). Returns how many things
    happened, and whether that was all of it. Does not commit."""
    happened = 0
    for _ in range(MAX_EVENTS):
        events = _pending(conn, until)
        if not events:
            return happened, True
        event = events[0]
        db.set_meta(conn, "now_min", max(db.get_meta(conn, "now_min", 0), event[0]), commit=False)
        happened += 1
        try:
            _apply(conn, event)
        except stalls.StallError:  # a person got there first or the day cannot take it: it is not tried again
            db.set_meta(conn, "world_skipped", sorted(set(db.get_meta(conn, "world_skipped", [])) | {_mark(event)}), commit=False)
    return happened, False
