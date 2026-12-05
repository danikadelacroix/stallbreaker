"""The people of the demo shop (spec 129): the staff, the technicians' full names and the customer
on each repair order. Every name is invented, and nothing but a name is kept for anyone."""

STAFF = [("manager", "Leela Nair", "manager"), ("parts", "Jaya Bose", "parts")]  # id, name, role

SURNAMES = {"Meera": "Iyer", "Kavya": "Reddy", "Riya": "Shah", "Ananya": "Das", "Diya": "Mehta",
            "Isha": "Verma", "Tara": "Joshi", "Nisha": "Pillai", "Pooja": "Rao", "Sana": "Qureshi"}

# One per repair order, in order of the order number. A longer day starts the list again.
CUSTOMERS = [
    "Daniel Bennett", "Priya Sharma", "Lucas Garcia", "Ngozi Okafor", "Hannah Nguyen", "Kabir Malhotra", "Elena Rossi",
    "Marcus Turner", "Aiko Sato", "Rohan Dsouza", "Grace Walker", "Samir Bhatt", "Sofia Lopez", "Peter Novak",
    "Chloe Coleman", "Imran Ahmed", "Nora Fernandes", "Omar Haddad", "Alice Kim", "Vikram Clark",
    "Maya Castillo", "Ethan Brooks", "Zara Sheikh", "Julian Meyer", "Anika Pandey", "Tomas Silva", "Leah Goldberg",
    "Farhan Siddiqui", "Ruth Mensah", "Arjun Kulkarni", "Clara Jensen", "Devika Menon", "Owen Murphy", "Lina Farouk",
    "Naveen Chandra", "Isabel Moreno", "Caleb Foster", "Tanvi Desai", "Amara Diallo", "Henry Lindqvist",
]


def technician_name(tech_id):
    """The full name of a technician. The first name is the id, so sentences that name a technician do not change."""
    return f"{tech_id} {SURNAMES[tech_id]}" if tech_id in SURNAMES else tech_id


def customer_of(ro_id):
    """The customer of a repair order, the same for every visitor and on every reset."""
    digits = "".join(c for c in ro_id if c.isdigit())
    return CUSTOMERS[(int(digits or 0) - 1001) % len(CUSTOMERS)]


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
