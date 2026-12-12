"""Each visitor's own demo day (spec 117), which several devices can share (spec 123).

Each change publishes an immutable numbered snapshot, and a create-only write decides competing
changes. Storage is read only when it has to be: to load the version a browser names, when a
server copy has no copy of the day, and, for a shared day, to look for newer versions every few
seconds. A browser that does not share its day already knows its newest version.
"""
import contextvars
import gzip
import json
import os
import re
import shutil
import threading
import time

from . import db, seed, shops

ID = re.compile(r"^[a-f0-9]{16,64}$")
DIR = os.environ.get("STALLBREAKER_DAYS", os.path.join(os.path.dirname(db.DB_PATH), "days"))

current = contextvars.ContextVar("demo_day", default=None)  # the day this request is about; None is the shared day
store = None  # set to a storage object with put(key, bytes) and get(key) -> bytes or None
_conns = {}
_looked = {}  # day -> when this server copy last looked in storage for a newer version
_behind = set()  # days for which this copy lost a write, so it knows something newer is in storage
LOOK_EVERY = 4  # seconds between two looks for the same day (spec 123 rule 2)
_now = time.monotonic
lock = threading.RLock()
request_locks = tuple(threading.Lock() for _ in range(64))


class StoreConflict(Exception):
    """That version was already saved, by another server copy."""


def _path(day):
    return os.path.join(DIR, f"{day}.db")


def _key(day, version):
    return f"days/{day}/v{version:06d}.db.gz"


def slot(day, shop):
    """The name a shop's part of a visitor's day is kept under: the day itself for Main Street, so days saved before
    there were two shops are still found (spec 144 rule 9)."""
    return day if shop == shops.MAIN else f"{day}-{shop}"


def _shop(day):
    """The shop a slot holds. A day id is hexadecimal, so a hyphen only ever comes before a shop."""
    return day.rsplit("-", 1)[1] if "-" in day else shops.MAIN


def _template(shop=shops.MAIN):
    """A freshly seeded day, built once per server copy and copied for each new visitor (seeding takes seconds)."""
    path = os.path.join(DIR, "_template.db" if shop == shops.MAIN else f"_template-{shop}.db")
    if not os.path.exists(path):
        if os.path.exists(seed.shipped(shop)):  # the seeded day that ships with the code (spec 118 rule 14)
            shutil.copyfile(seed.shipped(shop), path + ".tmp")
        else:
            conn = db.connect(path + ".tmp")
            seed.build(conn, shop=shop)
            conn.close()
        os.replace(path + ".tmp", path)
    return path


def _open(day):
    shop = _shop(day)
    if not os.path.exists(_path(day)):
        shutil.copyfile(_template(shop), _path(day))
    conn = db.connect(_path(day))
    if conn.execute("SELECT COUNT(*) FROM repair_orders").fetchone()[0] == 0:
        seed.build(conn, shop=shop)
    return conn


def connection(day):
    """The open database for this day, created and seeded on first use."""
    with lock:
        if day not in _conns:
            os.makedirs(DIR, exist_ok=True)
            _conns[day] = _open(day)
        return _conns[day]


def person_version_of(day):
    """The version of the last change a person made, or None for a day saved before this was kept (spec 154 rule 5)."""
    with lock:
        return db.get_meta(connection(day), "person_version")


def version_of(day):
    with lock:  # the connection is shared with requests running in other threads
        return db.get_meta(connection(day), "day_version", 0)


def _close(day):
    conn = _conns.pop(day, None)
    if conn is not None:
        conn.close()


def snapshot(day):
    with lock, open(_path(day), "rb") as file:
        return file.read()


def restore(day, data):
    with lock:
        _close(day)
        os.makedirs(DIR, exist_ok=True)
        path = _path(day)
        with open(path + ".restore", "wb") as file:
            file.write(data)
        os.replace(path + ".restore", path)


def catch_up(day, known, look=False):
    """Bring this server copy's day up to at least the browser's version. `look` asks for anything newer too,
    for a shared day or a request that names no version; that happens at most every LOOK_EVERY seconds (spec 123 rules 1, 2)."""
    with lock:
        has_local = day in _conns or os.path.exists(_path(day))
        version = version_of(day) if has_local else 0
        if store is None:
            if known > version:
                raise StoreConflict(day)
            connection(day)
            return version
        if known > version:
            data = store.get(_key(day, known))
            if data is None:
                raise StoreConflict(day)
            restore(day, gzip.decompress(data))
            version = known
        due = day not in _looked or _now() - _looked[day] >= LOOK_EVERY
        if not has_local or day in _behind or (look and due):  # a copy that has never seen the day, or just lost a write, always looks
            while (data := store.get(_key(day, version + 1))) is not None:
                restore(day, gzip.decompress(data))
                version += 1
            _looked[day] = _now()
            _behind.discard(day)
        connection(day)
        return version


def saved(day, previous, by_person=True):
    """Publish the next revision with a create-only write. `by_person` is False when only the clock moved the day
    on (spec 154 rule 5): a screen that has not seen that change is not out of date for it."""
    with lock:
        version = previous + 1
        db.set_meta(connection(day), "day_version", version)
        if by_person:
            db.set_meta(connection(day), "person_version", version)
        if store is not None:
            try:
                store.put(_key(day, version), gzip.compress(snapshot(day)))
            except StoreConflict:
                _behind.add(day)  # another copy saved this version first: look for it on the next request
                raise
        return version


_links = {}  # token -> (slot, shop), as this server copy has seen them


def _link_key(token):
    return f"links/{token}.json"


def save_link(token, slot, shop):
    """Remember which day and shop a customer's private link belongs to (spec 156 rule 1), so the link alone opens it.
    `slot` is None for the shared day. Kept in storage when there is one, else beside the local days."""
    data = json.dumps({"slot": slot, "shop": shop}).encode()
    with lock:
        if token in _links:
            return
        if store is not None:
            try:
                store.put(_link_key(token), data)
            except StoreConflict:
                pass  # already kept by another server copy: tokens are random, so it is this one
        else:
            os.makedirs(os.path.join(DIR, "links"), exist_ok=True)
            with open(os.path.join(DIR, "links", f"{token}.json"), "wb") as file:
                file.write(data)
        _links[token] = (slot, shop)


def find_link(token):
    """(slot, shop) for a customer's link, or None when no day has it."""
    with lock:
        if token in _links:
            return _links[token]
        if store is not None:
            data = store.get(_link_key(token))
        else:
            path = os.path.join(DIR, "links", f"{token}.json")
            data = open(path, "rb").read() if os.path.exists(path) else None
        if data is None:
            return None
        found = json.loads(data)
        _links[token] = (found["slot"], found["shop"])
        return _links[token]


def forget_local():
    """Close and delete every local day, as a fresh server copy would start. Used by the tests."""
    with lock:
        _looked.clear()
        _behind.clear()
        _links.clear()
        for day in list(_conns):
            _close(day)
        if os.path.isdir(DIR):
            for name in os.listdir(DIR):
                if name.endswith(".db") and not name.startswith("_"):
                    os.remove(os.path.join(DIR, name))


class BlobStore:
    """Vercel Blob, private. Each saved version is a new pathname, never overwritten."""

    def __init__(self):
        from vercel.blob import sync as blob  # only needed on the hosted copy
        self._blob = blob

    def put(self, key, data):
        try:
            self._blob.put_blob(key, data, access="private", content_type="application/gzip",
                                add_random_suffix=False, allow_overwrite=False)
        except self._blob.BlobError as e:
            if getattr(e, "status_code", None) == 409 or "already exist" in str(e).lower():
                raise StoreConflict(key) from e
            raise

    def get(self, key):
        try:
            return self._blob.get_blob(key, access="private").body
        except self._blob.BlobNotFoundError:
            return None


if os.environ.get("BLOB_READ_WRITE_TOKEN"):
    store = BlobStore()
