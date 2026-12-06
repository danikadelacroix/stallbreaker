"""Who is asking (spec 138).

Every request says which of the shop's people it comes from: the role, and for a technician which
one. This module reads that, refuses a request that does not say, and offers the checks the API
uses to decide what a person may do and what they are sent. The identity is claimed, not proven:
there are no passwords here, and this is the place a real sign-in would plug in.
"""
from typing import NamedTuple

from fastapi import Depends, Header, HTTPException

from . import shops

ROLES = ("manager", "technician", "parts")
CALLED = {"manager": "the service manager", "technician": "a technician", "parts": "the parts counter"}


class Caller(NamedTuple):
    role: str
    person: str | None  # the technician's id; nobody else needs one


NOT_HERE = "You are not signed in to this shop."


def caller(x_role: str | None = Header(default=None), x_person: str | None = Header(default=None, max_length=40)) -> Caller:
    """The person a request says it comes from. Refused (401) when it does not say (rule 1), and (403) when the person
    belongs to another shop than the one the request is for, or names another role's person (spec 144 rules 6, 7)."""
    if x_role not in ROLES or (x_role == "technician" and not x_person):
        raise HTTPException(status_code=401, detail="Sign in first.")
    shop = shops.here()
    if x_person:
        home = shops.home_of(x_person)
        if home is None and shop.id != shops.MAIN:
            raise HTTPException(status_code=401, detail="Sign in first.")
        if home is not None and home != shop.id:
            raise HTTPException(status_code=403, detail=NOT_HERE)
        theirs = next((s[2] for s in shop.staff if s[0] == x_person), "technician" if home else None)
        if home is not None and theirs != x_role:
            raise HTTPException(status_code=403, detail=NOT_HERE)
    elif shop.id != shops.MAIN:  # only Main Street's desk may still go unnamed, as it did before there were two shops
        raise HTTPException(status_code=401, detail="Sign in first.")
    return Caller(x_role, x_person if x_role == "technician" else None)


def only(*roles):
    """A check that the request comes from one of these roles. Refused (403) otherwise (rule 4)."""
    def check(c: Caller = Depends(caller)) -> Caller:
        if c.role not in roles:
            raise HTTPException(status_code=403, detail=f"Only {' or '.join(CALLED[r] for r in roles)} can do that.")
        return c
    return Depends(check)


ANYONE = Depends(caller)
MANAGER = only("manager")
DESK = only("manager", "parts")  # the two who deal with sources and stock


def name(conn, c):
    """The person's name, for the log (rule 10). A technician who is not on this day is refused (401)."""
    if c.role == "technician":
        row = conn.execute("SELECT name FROM technicians WHERE id = ?", (c.person,)).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="That technician is not on this day. Sign in again.")
        return row["name"]
    row = conn.execute("SELECT name FROM staff WHERE role = ?", (c.role,)).fetchone()
    return row["name"] if row else CALLED[c.role]


def refuse(why):
    raise HTTPException(status_code=403, detail=why)


def people(conn):
    """The names on the sign-in page: the shop, its staff and its technicians. Open to anyone (rule 2)."""
    home = conn.execute("SELECT id, name FROM stores WHERE is_home = 1").fetchone()
    return {"store": {"id": home["id"], "name": home["name"]},
            "staff": [{"id": r["id"], "name": r["name"], "role": r["role"]} for r in conn.execute("SELECT * FROM staff ORDER BY rowid")],
            "technicians": [{"id": r["id"], "name": r["name"]} for r in conn.execute("SELECT id, name FROM technicians ORDER BY rowid")]}


def day_for(c, day):
    """The day as this person is sent it. A technician gets their own repair orders only, with the bays, the shop's
    people and the clock: no other job, no other customer, no drafted plan (rule 6)."""
    if c.role != "technician":
        return day
    orders = [o for o in day["orders"] if o["technician"] == c.person]
    planned = [o for o in orders if o["end_min"] is not None]
    count = lambda status: sum(o["status"] == status for o in orders)
    return {**day, "sister_stores": [], "orders": orders, "open_proposal_id": None,
            "segments": [s for s in day["segments"] if s["technician"] == c.person],
            "summary": {"orders": len(orders), "done": count("done"), "in_progress": count("in_progress"),
                        "waiting_for_part": count("waiting_for_part"), "scheduled": count("scheduled"),
                        "promises_at_risk": sum(o["late"] for o in planned),
                        "requests_to_chase": sum(1 for o in orders for p in o["parts"] if p.get("request") and p["request"]["chase"] is not None),
                        "last_finish_min": max((o["end_min"] for o in planned), default=0)}}
