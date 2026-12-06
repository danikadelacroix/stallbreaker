# 135 Customers: who is waiting, and who has been told

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 103, 125, 129, 130 · **Code:** `backend/customers.py`, `frontend/src/CustomersPage.tsx`, `frontend/src/roles/Shell.tsx`

## Why

When a plan makes a car late, the service manager gets one card on Schedule: tell this customer.
There is nowhere to see every customer of the day: whose car is ready, whose is still waiting,
who was promised a time that will not be met, and who has already been told.

## Rules

1. Customers is the service manager's fourth page, after Repair orders. Technicians (136) and
   Activity follow it.
2. It lists every customer with a car in today, one row each: the customer and vehicle, the order
   and job, the promised time, when the plan has the car ready, where the car is, and whether the
   customer has been told.
3. The car is **Ready** when its job is done, **In the bay** while it is worked on, **Waiting
   for a part** when it is stopped, and **Not started** otherwise.
4. A car is late when the plan finishes it after its promise. The row says by how many minutes.
5. When an approved plan makes a car late, its customer is the manager's to tell (125 rule 6).
   The row says **To tell** until the manager marks it, then **Told** with the time. A newer plan
   with a new time makes it **To tell** again (125 rule 8). Other rows leave this column empty.
6. A row opens to the message for the customer, with a mark when a model drafted it, a button to
   copy it, and "Told". "Told" is the same step as on Schedule (125 rule 7): done in one place,
   it is done in both. A row with no message says in one line how the car stands against its
   promise.
7. Customers to tell come first, then the other late cars, then the rest by promised time. Tabs
   filter by All, To tell, Waiting (cars not ready yet) and Ready, each with its count. A search
   box filters by customer, vehicle or order.
8. The page sends nothing to anyone outside the shop. Reading it changes nothing.
9. A person with more than five pages gets the first four in the bar along the bottom of a phone,
   and "More" for the rest (this changes 130 rule 11 for the service manager). Repair orders is
   "Orders" there.

## API

`GET /api/customers` gives `now_min`, `counts` and `customers`.

- `counts`: `{total, ready, waiting, late, to_tell, told}`; `ready` and `waiting` add up to `total`.
- `customers`, one per repair order: `ro_id`, `customer`, `vehicle`, `description`, `technician`,
  `bay`, `start_min`, `promise_min`, `ready_min` (the planned finish), `late_min` (0 when on
  time), `car` (`ready`, `in_bay`, `waiting_for_part`, `not_started` or `not_planned`), `tell`
  (`to_tell`, `told` or null) and `message` (`{notice_id, text, written_by, drafted_min,
  told_min}` or null).

Marking a customer told is `POST /api/notices/{id}/done`, as before.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 2: 40 customers, one per repair order, each with a name; ready and waiting add up to 40; in the morning nobody is late and nobody is to tell | `test_every_customer_is_listed_once` |
| A2 | Rule 3: each car's state follows its job | `test_the_car_follows_the_job` |
| A3 | Rules 4, 5, 7: after the plan for RO-1013 is approved, its customer is first, to tell, late by the plan's minutes, with the message that was on the card | `test_a_late_car_is_to_tell` |
| A4 | Rules 5, 6: after "Told" the row says told with the time, nobody is to tell, and Schedule no longer asks | `test_told_is_told_everywhere` |
| A5 | Rule 7: to tell, then late, then by promised time | `test_the_order_of_the_list` |
| A6 | Rule 8: asking for the page changes nothing | `test_customers_changes_nothing` |
| M1 | Rules 1, 2, 6, 7: the page at 1440 and 375 px, the tabs, the search, an opened row, copying and "Told" | manual |
| M2 | Rule 9: the bar and "More" on a phone | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane, as Leela Nair. A1 to A6 pass. M1: at
1440 px the page lists 40 customers and in the morning the tabs read All 40, To tell 0, Waiting 27,
Ready 13. After the plan for RO-1013 was approved Sofia Lopez is first, 30 min late and "To tell";
her row opens to the drafted message, the job, Pooja Rao, Bay 4 and 11:30 to 14:30. "Copy the
message" turns to "Copied", also in a browser that blocks the clipboard, where the page copies the
older way. "Told" marks the row "Told 10:30", empties the To tell tab ("Nobody is waiting to be
told.") and takes the count off Schedule. Searching "tucson" leaves eight rows and "ro-1013" one.
At 375 px the table scrolls inside its card, each row carries its line ("Promised 14:00 · ready
14:30 · to tell"), and an opened row stays the width of the screen. Seen in both themes. M2: on a
phone the bar reads Today, Schedule, Orders, Customers, More; More opens Technicians and Activity,
marks the one that is open and closes on a tap outside. B1: `npm run build` passes.

## Out of scope

Sending a text or an email, a customer's phone number or history, and customers on other days.
