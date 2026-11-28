"""Each visitor's own demo day (spec 117).

Each change publishes an immutable numbered snapshot. Workers check for newer revisions
before handling requests and use a create-only write to decide competing changes.
"""
import contextvars
import gzip
import os
import re
import shutil
import threading

from . import db, seed

ID = re.compile(r"^[a-f0-9]{16,64}$")
DIR = os.environ.get("STALLBREAKER_DAYS", os.path.join(os.path.dirname(db.DB_PATH), "days"))

current = contextvars.ContextVar("demo_day", default=None)  # the day this request is about; None is the shared day
store = None  # set to a storage object with put(key, bytes) and get(key) -> bytes or None
_conns = {}
lock = threading.RLock()
request_locks = tuple(threading.Lock() for _ in range(64))


class StoreConflict(Exception):
    """That version was already saved, by another server copy."""


def _path(day):
    return os.path.join(DIR, f"{day}.db")


def _key(day, version):
    return f"days/{day}/v{version:06d}.db.gz"


def _template():
    """A freshly seeded day, built once per server copy and copied for each new visitor (seeding takes seconds)."""
    path = os.path.join(DIR, "_template.db")
    if not os.path.exists(path):
        if os.path.exists(seed.SHIPPED):  # the seeded day that ships with the code (spec 118 rule 14)
            shutil.copyfile(seed.SHIPPED, path + ".tmp")
        else:
            conn = db.connect(path + ".tmp")
            seed.build(conn)
            conn.close()
        os.replace(path + ".tmp", path)
    return path


def _open(day):
    if not os.path.exists(_path(day)):
        shutil.copyfile(_template(), _path(day))
    conn = db.connect(_path(day))
    if conn.execute("SELECT COUNT(*) FROM repair_orders").fetchone()[0] == 0:
        seed.build(conn)
    return conn


def connection(day):
    """The open database for this day, created and seeded on first use."""
    with lock:
        if day not in _conns:
            os.makedirs(DIR, exist_ok=True)
            _conns[day] = _open(day)
        return _conns[day]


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


def catch_up(day, known):
    """Follow the immutable revision chain, using the browser's revision as a minimum."""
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
        while (data := store.get(_key(day, version + 1))) is not None:
            restore(day, gzip.decompress(data))
            version += 1
        connection(day)
        return version


def saved(day, previous):
    """Publish the next revision with a create-only write."""
    with lock:
        version = previous + 1
        db.set_meta(connection(day), "day_version", version)
        if store is not None:
            store.put(_key(day, version), gzip.compress(snapshot(day)))
        return version


def forget_local():
    """Close and delete every local day, as a fresh server copy would start. Used by the tests."""
    with lock:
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
