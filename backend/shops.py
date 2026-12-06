"""The shops of the dealer group (spec 144).

Each shop has its own people, bays, repair orders and shelf, in its own database. This is the list of shops and of
who belongs to which: the one place that knows there is more than one. Everything else is handed a database and
works on the shop it holds. Every name is invented.
"""
import contextvars
from typing import NamedTuple

MAIN = "main"
current = contextvars.ContextVar("shop", default=MAIN)  # the shop this request is for


class Profile(NamedTuple):
    id: str
    name: str
    seed: int
    orders: int
    first_order: int          # the number of its first repair order
    technicians: tuple        # (id, surname): the id is the first name
    lifts: int
    flats: int
    staff: tuple              # (id, name, role)
    customers: tuple          # one per repair order, in order of the order number


SHOPS = {
    MAIN: Profile(
        MAIN, "Main Street", 2026, 40, 1001,
        (("Meera", "Iyer"), ("Kavya", "Reddy"), ("Riya", "Shah"), ("Ananya", "Das"), ("Diya", "Mehta"),
         ("Isha", "Verma"), ("Tara", "Joshi"), ("Nisha", "Pillai"), ("Pooja", "Rao"), ("Sana", "Qureshi")),
        8, 2, (("manager", "Leela Nair", "manager"), ("parts", "Jaya Bose", "parts")),
        ("Daniel Bennett", "Priya Sharma", "Lucas Garcia", "Ngozi Okafor", "Hannah Nguyen", "Kabir Malhotra", "Elena Rossi",
         "Marcus Turner", "Aiko Sato", "Rohan Dsouza", "Grace Walker", "Samir Bhatt", "Sofia Lopez", "Peter Novak",
         "Chloe Coleman", "Imran Ahmed", "Nora Fernandes", "Omar Haddad", "Alice Kim", "Vikram Clark",
         "Maya Castillo", "Ethan Brooks", "Zara Sheikh", "Julian Meyer", "Anika Pandey", "Tomas Silva", "Leah Goldberg",
         "Farhan Siddiqui", "Ruth Mensah", "Arjun Kulkarni", "Clara Jensen", "Devika Menon", "Owen Murphy", "Lina Farouk",
         "Naveen Chandra", "Isabel Moreno", "Caleb Foster", "Tanvi Desai", "Amara Diallo", "Henry Lindqvist")),
    "lake": Profile(
        "lake", "Lakeside", 2031, 24, 2001,
        (("Asha", "Kapoor"), ("Bhavna", "Rane"), ("Chitra", "Bhat"), ("Gauri", "Sinha"), ("Hema", "Thakur"), ("Jyoti", "Naik")),
        4, 2, (("lake-manager", "Farah Khan", "manager"), ("lake-parts", "Mitali Sen", "parts")),
        ("Oliver Hayes", "Sneha Agarwal", "Mateo Ruiz", "Abena Owusu", "Linh Tran", "Rahul Saxena", "Giulia Conti",
         "Derek Olsen", "Yuki Tanaka", "Neil Pinto", "Emma Lawson", "Harish Rao", "Camila Vega", "Jakub Horak",
         "Megan Doyle", "Yusuf Rahman", "Tara Lobo", "Karim Nasser", "Jin Park", "Aditya Bose",
         "Lucia Herrera", "Noah Whitfield", "Sara Mirza", "Felix Braun")),
}


def get(shop_id):
    """The shop with this id, or None."""
    return SHOPS.get(shop_id)


def here():
    """The shop this request is for."""
    return SHOPS[current.get()]


def home_of(person):
    """The shop a technician or staff id belongs to, or None for an id no shop knows."""
    for shop in SHOPS.values():
        if any(person == t[0] for t in shop.technicians) or any(person == s[0] for s in shop.staff):
            return shop.id
    return None


def listing():
    """What the sign-in page shows before a shop is chosen."""
    return [{"id": s.id, "name": s.name, "technicians": len(s.technicians), "bays": s.lifts + s.flats, "orders": s.orders} for s in SHOPS.values()]
