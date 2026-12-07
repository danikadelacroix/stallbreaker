"""SQLite storage for the prototype. One file, plain SQL, no ORM."""
import json
import os
import sqlite3
import time
from contextvars import ContextVar
from uuid import NAMESPACE_URL, uuid5

DB_PATH = os.environ.get("STALLBREAKER_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "stallbreaker.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS stores (id TEXT PRIMARY KEY, name TEXT NOT NULL, is_home INTEGER NOT NULL, shuttle_minutes INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS suppliers (id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, lead_minutes INTEGER NOT NULL, surcharge REAL NOT NULL);
CREATE TABLE IF NOT EXISTS technicians (id TEXT PRIMARY KEY, name TEXT NOT NULL, skills TEXT NOT NULL);
-- The people who sign in besides the technicians (spec 129). role: 'manager' or 'parts'.
CREATE TABLE IF NOT EXISTS staff (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bays (id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parts (id TEXT PRIMARY KEY, name TEXT NOT NULL, unit_cost REAL NOT NULL, series_id TEXT);
CREATE TABLE IF NOT EXISTS stock (store_id TEXT NOT NULL, part_id TEXT NOT NULL, on_hand INTEGER NOT NULL, PRIMARY KEY (store_id, part_id));
-- roll_out_min: technician minutes to make a dismantled car movable (NULL = it cannot be moved); set_up_min: extra minutes to set it up again.
CREATE TABLE IF NOT EXISTS job_types (code TEXT PRIMARY KEY, description TEXT NOT NULL, minutes INTEGER NOT NULL, skill TEXT NOT NULL, bay_kinds TEXT NOT NULL,
  roll_out_min INTEGER, set_up_min INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS job_type_parts (code TEXT NOT NULL, part_id TEXT NOT NULL, qty INTEGER NOT NULL, PRIMARY KEY (code, part_id));
CREATE TABLE IF NOT EXISTS repair_orders (
  id TEXT PRIMARY KEY, vehicle TEXT NOT NULL, job_code TEXT NOT NULL, description TEXT NOT NULL, minutes INTEGER NOT NULL,
  skill TEXT NOT NULL, bay_kinds TEXT NOT NULL, release_min INTEGER NOT NULL, promise_min INTEGER NOT NULL,
  roll_out_min INTEGER, set_up_min INTEGER NOT NULL DEFAULT 0, customer TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS ro_parts (ro_id TEXT NOT NULL, part_id TEXT NOT NULL, qty INTEGER NOT NULL, PRIMARY KEY (ro_id, part_id));
CREATE TABLE IF NOT EXISTS assignments (ro_id TEXT PRIMARY KEY, start_min INTEGER NOT NULL, end_min INTEGER NOT NULL, tech_id TEXT NOT NULL, bay_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at_min INTEGER NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL);
-- A proposal is the set of plan options offered for one stall, kept so a refresh or a second browser sees the same thing.
CREATE TABLE IF NOT EXISTS proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, created_min INTEGER NOT NULL, plan_version INTEGER NOT NULL,
  ro_id TEXT NOT NULL, part_id TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL);
-- Extra pieces of a stalled job: the work done before the stall, and the time its bay is blocked waiting for the part.
CREATE TABLE IF NOT EXISTS segments (id INTEGER PRIMARY KEY AUTOINCREMENT, ro_id TEXT NOT NULL, kind TEXT NOT NULL,
  start_min INTEGER NOT NULL, end_min INTEGER NOT NULL, tech_id TEXT, bay_id TEXT NOT NULL);
-- A part that has been ordered. state: 'requested', then 'confirmed' by the source, then 'received' here.
-- requested_min: when it was ordered. moved_from: the source this request was moved away from, which is not offered as its backup.
CREATE TABLE IF NOT EXISTS reported_shortages (ro_id TEXT NOT NULL, part_id TEXT NOT NULL, review_reason TEXT, PRIMARY KEY (ro_id, part_id));
CREATE TABLE IF NOT EXISTS sourced (ro_id TEXT NOT NULL, part_id TEXT NOT NULL, source_id TEXT NOT NULL, source_name TEXT NOT NULL,
  arrives_min INTEGER NOT NULL, cost REAL NOT NULL, state TEXT NOT NULL DEFAULT 'requested', requested_min INTEGER NOT NULL DEFAULT 0,
  moved_from TEXT, PRIMARY KEY (ro_id, part_id));
-- What an approved plan asks of a person (spec 125): kind 'plan_changed' for a technician (who) to see that a job moved,
-- 'tell_customer' for the service manager. done_min: when it was seen or the customer told. closed_because: 'replaced' by a newer plan.
-- Kind 'cancel_order' asks the parts counter to cancel the request with a source a plan moved away from (spec 141).
-- Kind 'note' is a technician's own words for the service manager (spec 140): who is the sender, ro_id is '' when it names no job.
CREATE TABLE IF NOT EXISTS notices (id INTEGER PRIMARY KEY AUTOINCREMENT, created_min INTEGER NOT NULL, log_id INTEGER NOT NULL, kind TEXT NOT NULL,
  ro_id TEXT NOT NULL, who TEXT, title TEXT NOT NULL, text TEXT NOT NULL, written_by TEXT, done_min INTEGER, closed_because TEXT);
-- A job is started and finished by a person (spec 139): when on the shop's clock, and who said it.
CREATE TABLE IF NOT EXISTS job_marks (ro_id TEXT PRIMARY KEY, started_min INTEGER NOT NULL, started_by TEXT, done_min INTEGER, done_by TEXT);
-- A photo the job's technician took (spec 140): a JPEG of at most 300 KB, at most three for one job. by_name: who added it.
CREATE TABLE IF NOT EXISTS photos (id TEXT PRIMARY KEY, ro_id TEXT NOT NULL, at_min INTEGER NOT NULL, by_name TEXT, image BLOB NOT NULL);
-- A repair order added during the day (spec 142), in the order they were added. The shelf's stock serves these last.
CREATE TABLE IF NOT EXISTS added_orders (ro_id TEXT PRIMARY KEY, added_min INTEGER NOT NULL, by_name TEXT);
-- A part came in before its job was due to start, and the job could finish sooner (spec 146): what the service manager
-- is offered, as worked out for one version of the plan.
CREATE TABLE IF NOT EXISTS early_offers (ro_id TEXT PRIMARY KEY, part TEXT NOT NULL, came_min INTEGER NOT NULL, plan_version INTEGER NOT NULL, payload TEXT NOT NULL);
-- What the source of an ordered part said that the plan cannot absorb (spec 147): why is 'new_time', 'cannot_supply' or 'no_answer'.
-- It is kept apart from the plans drawn up for it, so it outlives them until the service manager decides or the part is here.
CREATE TABLE IF NOT EXISTS source_said (ro_id TEXT NOT NULL, part_id TEXT NOT NULL, request_id TEXT NOT NULL, why TEXT NOT NULL,
  arrives_min INTEGER, at_min INTEGER NOT NULL, PRIMARY KEY (ro_id, part_id));
"""
TABLES = ["stores", "suppliers", "technicians", "staff", "bays", "parts", "stock", "job_types", "job_type_parts",
          "repair_orders", "ro_parts", "assignments", "meta", "audit_log", "proposals", "segments", "sourced", "reported_shortages", "notices", "job_marks", "photos", "added_orders", "early_offers", "source_said"]


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    columns = lambda table: {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    if "roll_out_min" not in columns("repair_orders") or "state" not in columns("sourced"):
        # A database from an older version. It only holds the demo day, so rebuild it empty; it is seeded again on first use.
        for t in TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {t}")
        conn.executescript(SCHEMA)
    # Older snapshots can be opened independently by multiple workers. Give legacy requests the
    # same identity on each worker until the first new snapshot is published.
    with conn:
        if "public_id" not in columns("proposals"):
            conn.execute("ALTER TABLE proposals ADD COLUMN public_id TEXT")
            conn.execute("UPDATE proposals SET status = 'replaced' WHERE status = 'open'")
        if "request_id" not in columns("sourced"):
            conn.execute("ALTER TABLE sourced ADD COLUMN request_id TEXT")
            conn.execute("ALTER TABLE sourced ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
            namespace = uuid5(NAMESPACE_URL, os.path.basename(path or DB_PATH))
            for row in conn.execute("SELECT rowid, ro_id, part_id, source_id, requested_min FROM sourced").fetchall():
                identity = uuid5(namespace, repr(tuple(row)))
                conn.execute("UPDATE sourced SET request_id = ? WHERE rowid = ?", (identity.hex, row["rowid"]))
        if "customer" not in columns("repair_orders"):  # a day saved before the people had names (spec 129)
            conn.execute("ALTER TABLE repair_orders ADD COLUMN customer TEXT NOT NULL DEFAULT ''")
        if "review_reason" not in columns("reported_shortages"):
            conn.execute("ALTER TABLE reported_shortages ADD COLUMN review_reason TEXT")
        from .people import fill

        fill(conn)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS proposal_public_id ON proposals(public_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS supplier_request_id ON sourced(request_id)")
    seed_value = get_meta(conn, "seed")
    if seed_value is not None and not get_meta(conn, "separate_readiness"):
        from .seed import restore_legacy_readiness

        restore_legacy_readiness(conn, seed_value)
        conn.execute("UPDATE proposals SET status = 'replaced' WHERE status = 'open'")
        set_meta(conn, "separate_readiness", True)
    return conn


def wipe(conn):
    for t in TABLES:
        conn.execute(f"DELETE FROM {t}")
    conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('audit_log', 'segments')")
    conn.commit()


clock_limit = ContextVar("clock_limit", default=None)


def _stored_meta(conn, key, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def proposal_clock(conn):
    row = conn.execute(
        "SELECT created_min FROM proposals WHERE status = 'open' AND plan_version = ? ORDER BY id DESC LIMIT 1",
        (_stored_meta(conn, "plan_version", 1),),
    ).fetchone()
    return row["created_min"] if row else None


def get_meta(conn, key, default=None):
    value = _stored_meta(conn, key, default)
    if key != "now_min":
        return value
    anchor = _stored_meta(conn, "clock_anchor")
    if anchor is None:
        return value
    elapsed = max(0, int((time.time() - anchor) // 60))
    limit = clock_limit.get()
    if limit is None:
        limit = proposal_clock(conn)
    return min(value + elapsed, 600 if limit is None else limit)


def anchor_clock(conn, minute, *, commit=True):
    set_meta(conn, "now_min", minute, commit=False)
    set_meta(conn, "clock_anchor", time.time(), commit=commit)


def bump_plan_version(conn):
    """The day changed, so any plan drafted before this moment must not be approved."""
    set_meta(conn, "plan_version", get_meta(conn, "plan_version", 1) + 1)


def set_meta(conn, key, value, *, commit=True):
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
    if commit:
        conn.commit()
