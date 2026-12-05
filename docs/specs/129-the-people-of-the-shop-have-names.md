# 129 The people of the shop have names

**Status:** Proposed · **Owner:** danikadelacroix · **Depends on:** 002, 103, 116 · **Code:** `backend/people.py`, `backend/seed.py`, `backend/db.py`, `backend/repo.py`

## Why

The screens say "the service manager" and "the customer of RO-1013". A shop runs on names: who is
signed in, whose job it is, whose car it is. Without them nobody can sign in as a person, and a
repair order cannot say who is waiting for the car.

## Rules

1. The shop has a named service manager and a named parts counter lead.
2. The ten technicians have full names. A technician's first name stays their id, so every sentence
   that names a technician reads as before.
3. Every repair order has a customer with a full name. The names are the same on every reset and
   for every visitor.
4. Every name is invented. No phone number, email or address is kept for anyone.
5. `/api/day` gives the staff and each order's customer.
6. A customer's name is never sent to a model: it is not in the facts a customer message is drafted
   from, and the message is addressed by the vehicle and the repair order as before (103).
7. A day saved before this spec gets its names the next time it is opened. Nothing else in it
   changes: the plan, the stock, the log and its version stay as they were.

## API

`GET /api/day` adds:

- `staff`: `[{id, name, role}]`, with `role` `manager` or `parts`.
- `technicians[].name`: the full name. `technicians[].id` is unchanged.
- `orders[].customer`: the customer's full name.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 2, 5: the day names its service manager and parts counter lead; each technician has a full name that starts with their id | `test_the_staff_have_names` |
| A2 | Rules 3, 5: each of the 40 orders has a customer with a first and last name, and a reset gives the same names | `test_every_repair_order_has_a_customer` |
| A3 | Rule 6: no customer's name is in what a model is sent for a plan's words | `test_a_customers_name_is_not_sent_to_the_model` |
| A4 | Rule 7: a day saved without names gets them on opening, with its plan and version unchanged | `test_an_older_day_gets_its_names` |

## Out of scope

Contact details, a customer record with a history, and telling the customer from the app. The
service manager copies the drafted message and sends it their own way (125).
