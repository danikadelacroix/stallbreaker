"""The people of the demo shop (spec 129): the staff, the technicians' full names and the customer
on each repair order. Every name is invented, and nothing but a name is kept for anyone."""

from . import shops

_MAIN = shops.SHOPS[shops.MAIN]
STAFF = list(_MAIN.staff)  # id, name, role: Main Street's, for a day saved before the staff had names
SURNAMES = {first: last for shop in shops.SHOPS.values() for first, last in shop.technicians}
CUSTOMERS = list(_MAIN.customers)


def technician_name(tech_id):
    """The full name of a technician. The first name is the id, so sentences that name a technician do not change."""
    return f"{tech_id} {SURNAMES[tech_id]}" if tech_id in SURNAMES else tech_id


def customer_of(ro_id, shop=None):
    """The customer of a repair order, the same for every visitor and on every reset. Each shop has its own (spec 144)."""
    shop = shop or _MAIN
    digits = "".join(c for c in ro_id if c.isdigit())
    return shop.customers[(int(digits or 0) - shop.first_order) % len(shop.customers)]


def fill(conn):
    """Give a seeded day the names it lacks: one saved before spec 129 has none. A day that has them is left alone."""
    if conn.execute("SELECT COUNT(*) FROM repair_orders").fetchone()[0] == 0:
        return  # not seeded yet: the seed writes the names
    if conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0] == 0:
        conn.executemany("INSERT INTO staff VALUES (?, ?, ?)", STAFF)
    for r in conn.execute("SELECT id FROM technicians WHERE name = id").fetchall():
        conn.execute("UPDATE technicians SET name = ? WHERE id = ?", (technician_name(r["id"]), r["id"]))
    for r in conn.execute("SELECT id FROM repair_orders WHERE customer = ''").fetchall():
        conn.execute("UPDATE repair_orders SET customer = ? WHERE id = ?", (customer_of(r["id"]), r["id"]))
