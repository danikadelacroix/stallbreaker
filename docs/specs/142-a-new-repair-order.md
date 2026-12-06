# 142 A new repair order, and when it can be ready

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 116, 138, 139, 141 · **Code:** `backend/new_order.py`, `backend/repo.py`, `backend/feed.py`, `frontend/src/NewOrder.tsx`, `frontend/src/App.tsx`

## Why

Every repair order in the app was there when the day began. A customer who drives in at eleven
had no way onto the plan, and the service manager had no answer to the first thing that customer
asks: when can it be ready?

## Rules

**The answer before the promise**

1. The service manager picks one of the shop's job types and is told the earliest the car can be
   ready: the start, the finish, the technician and the bay. Asking changes nothing.
2. The answer is the earliest time from now at which a technician with the skill for the job and
   a bay of the right kind are both free for the whole job. No job already planned moves. A job
   that would finish after the shop closes at 18:00 has no answer for today.
3. The answer names each part the job needs that is not on the shelf for it. The shelf's stock
   stays with the jobs that were planned first: a new order never takes a part an earlier order
   was counting on.
4. Given a promised time, the answer says whether the job would be late and by how many minutes.

**Adding it**

5. The service manager adds the order with the customer's name, the vehicle, the job type and
   the promised time. It gets the next order number and the place the answer named, worked out
   again at that moment.
6. A promise earlier than the earliest finish is allowed. The order is then late from the start
   and shows as late everywhere a late order does.
7. A promise in the past, a job type the shop does not do, or a blank name or vehicle is refused
   (422). An order with no place today is refused (409) and nothing is kept.
8. The place is checked by the planner's own checker before it is kept: the right skill, the
   right kind of bay, the full length of the job, not in the past, and nobody and no bay used
   twice.
9. From then on the order is like any other: its technician sees it, it can be started and
   finished, a part it lacks can be ordered ahead or reported, and the next plan the solver
   makes takes it into account.

**Who is told**

10. The log keeps the new order with who added it. The technician it was given to hears "New job
    for you". The parts counter hears of it when it needs a part that is not on the shelf.
11. Only the service manager asks for the answer or adds an order (403 otherwise).

## API

`GET /api/job-types` answers `[{code, description, minutes, parts: [{part_id, name, qty}]}]`.

`GET /api/orders/quote?job_code=PADS&promise_min=420` answers
`{job_code, description, minutes, start_min, ready_min, technician, technician_name, bay, short: [{part_id, name}], promise_min, late_min}`.
With no place today `start_min`, `ready_min`, `technician` and `bay` are null. `promise_min` is
optional; without it `late_min` is null.

`POST /api/orders` with `{customer, vehicle, job_code, promise_min}` answers `{order, day}`,
where `order` is the quote it was placed with plus `ro_id`. The log gains `order_added` with
`{ro_id, customer, vehicle, description, technician, bay, start_min, end_min, promise_min, short, by}`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 2: the answer is a free technician with the skill and a free bay of the right kind, from now, and asking changes nothing | `test_the_quote_is_a_free_technician_and_bay` |
| A2 | Rule 2: no earlier start is free for any technician and bay that could do the job | `test_no_earlier_place_is_free` |
| A3 | Rules 5, 9, 10: the order is added where the quote said, with the next number, nothing else moves, the log names who added it and its technician is sent it | `test_an_order_is_added_where_the_quote_said` |
| A4 | Rule 8: after several orders are added nobody and no bay is used twice | `test_nobody_is_booked_twice` |
| A5 | Rules 3, 10: a job needing a part with none to spare is told so, takes no earlier order's part, and the parts counter hears of it | `test_a_new_order_does_not_take_an_earlier_orders_part` |
| A6 | Rules 4, 6: a promise before the earliest finish is kept and the order is late | `test_an_early_promise_is_late_from_the_start` |
| A7 | Rules 7, 11: a past promise, an unknown job, a blank name, and anyone but the service manager are refused, and nothing is kept | `test_a_bad_order_is_refused` |
| A8 | Rule 9: the solver's next plan includes the new order | `test_the_next_plan_includes_the_new_order` |
| M1 | Rules 1 to 6 on screen as the service manager at 1440 px and 375 px | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane as the service manager. A1 to A8 pass.
M1 at 1440 px on the demo day at 10:30: Repair orders has "New repair order". Choosing "Oil
service · 45 min" answers "Earliest ready 13:55", "Diya Mehta · Bay 4 · starts 13:10 · 45 min"
and "Not on the shelf for this job: oil filter", and suggests a promise of 14:30. A promise of
13:30 reads "would be 25 min late". After "Add repair order" the page says "RO-1041 added: Diya
Mehta, Bay 4, 13:10 to 13:55.", the table counts 41 orders, the board shows 1041 in Bay 4, and
Activity lists it with who added it. Diya's bell reads "New job for you: RO-1041, oil service
on the 2021 Toyota Camry. Bay 4 at 13:10." and the job is on her page; the parts counter's bell
names the oil filter. With the clock at 17:30 a water pump replacement answers "No place today"
and the button stays off. At 375 px the form is one column and does not scroll sideways.

Also checked through the API on a day with four added orders: every page's data loads for each
role, the new order's missing part is listed on Parts check and can be ordered ahead, and a
stall on the new order is planned and approved with nobody booked twice.

On the demo day every technician is busy until 13:10, so that is the earliest start for any job
at 10:30. Not checked: the dark theme, a real phone, and the live site. The time field is the
browser's own, so it shows 12-hour or 24-hour time as the device is set.

On the live site, 6 Dec 2026, after the push, in the dark theme at 1440 px, on a day saved
before this spec was built: a wheel alignment answered "Earliest ready 14:10", "Nisha Pillai ·
Bay 9 · starts 13:10 · 1 h", and adding it read "RO-1041 added: Nisha Pillai, Bay 9, 13:10 to
14:10." with 41 orders in the table.

## Out of scope

Changing or cancelling an order. A car that arrives later in the day: the car is taken to be
here now. Importing orders from a file or a dealer system; this form writes the same tables such
a feed would. Moving other jobs to fit the new one in: that is the solver's work, on the next
plan. A technician whose started job is running over is taken to be free at its planned end.
