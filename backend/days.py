"""Each visitor's own demo day (spec 117).

A browser names its day with a random id and sends the highest version of it that it has seen. Every
change saves a new numbered version to private storage under its own name, so a saved version is never
overwritten and a cached copy is never stale. A server copy that is behind loads the version the browser
names before answering; one that is up to date never touches storage. Without storage (a laptop), days
are local files.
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


def catch_up(day, known):
    """Before a request: if this copy is behind the version the browser has seen, load that version."""
    if store is None:
        return
    with lock:
        has_local = day in _conns or os.path.exists(_path(day))
        if has_local and version_of(day) >= known:
            return
        if known <= 0:
            return  # a brand-new day: nothing saved yet
        data = store.get(_key(day, known))
        if data is None:
            return  # storage lost it; carry on with what is here
        _close(day)
        os.makedirs(DIR, exist_ok=True)
        with open(_path(day), "wb") as f:
            f.write(gzip.decompress(data))
        _conns[day] = db.connect(_path(day))


def saved(day, known=0):
    """After a request that changed the day: raise its version and save that version. Returns the new version."""
    with lock:
        conn = connection(day)
        version = max(version_of(day), known) + 1
        db.set_meta(conn, "day_version", version)
        conn.commit()
        if store is not None:
            with open(_path(day), "rb") as f:
                body = gzip.compress(f.read())
            try:
                store.put(_key(day, version), body)
            except StoreConflict:
                pass  # another copy saved this number at the same moment; spec 117 out of scope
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
            self._blob.put_blob(key, data, access="private", content_type="application/gzip", allow_overwrite=False)
        except self._blob.BlobError as e:
            if "exist" in str(e).lower():
                raise StoreConflict(key) from e
            raise

    def get(self, key):
        try:
            return self._blob.get_blob(key, access="private").body
        except self._blob.BlobNotFoundError:
            return None


if os.environ.get("BLOB_READ_WRITE_TOKEN"):
    store = BlobStore()
