# 146 A new time said in plain words, and a part that comes early

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 114, 121, 125, 127, 141 · **Code:** `backend/intake.py`, `backend/stalls.py`, `backend/roles.py`, `backend/app.py`, `frontend/src/Inbox.tsx`

## Why

Three things went wrong on the demo day when the app was used the way a shop would use it.

A source rarely gives a new clock time. It says "the kit will be an hour late". That note was
read as "arrives 11:30", the time the kit was already due, so the plan looked safe when it was
not.

The parts counter's note box depends on the reader. With no model answering, "local vendor says
the gasket kit comes at 12:30 now" came back as "Could not tell which repair order this is
about", although one gasket kit was on order in the whole shop. "Gasket kit for 1013 delayed 45
minutes" came back as "already on its way".

And good news did nothing. The kit came in at 10:30, an hour before the plan expected it. The
job stayed at 11:30, its technician stood idle for an hour, and the car was still ready after
its promise. Nobody was told the job could go back to where it started.

## Rules

**A delay said as a length**

1. A note about a part already ordered may give its delay as a length: "an hour late", "delayed
   45 minutes", "running half an hour behind", "delayed by an hour and a half". The new time is
   the time the part was due plus that length.
2. "In an hour", "another 45 minutes" and "two hours away" count from now, not from the time it
   was due.
3. A length is only a delay when the words around it say so. "The job takes 2 hours" gives no
   new time.
4. When a note gives a length and no clock time, the new time is worked out in code from the
   length, whoever read the note. A model's own guess at the clock time is not used.

**A note that only gives a new time**

5. A note that names a part already ordered and gives a later time for it is read as that part
   running late, even when it names no repair order, as long as one ordered part in the shop
   fits. If more than one fits, the note comes back unclear and asks for the repair order
   number. A source the note names, and the technician who wrote it, narrow the choice first.
6. This reading is only tried when the note would otherwise come back unclear. Every note that
   read as something before reads the same now.

**A part that comes early**

7. When a part that a plan was approved for is marked received before its job is due to start
   (or to go on, for a car waiting in its bay), and nothing else the job needs is outstanding,
   the shop works out whether the job could finish sooner: first with no other job moving, then
   with the jobs that plan had moved free to move again. No other job may end later than it
   does now. The earlier finish wins, and when both are the same, the one that moves nothing
   else. A part ordered ahead for a job that never moved changes nothing when it comes early.
8. The job keeps its technician and its bay where they are free. A car waiting in its bay stays
   in that bay.
9. If the job can finish sooner, the service manager gets one item, "Part came early", that
   says what came and when, the job's new start, bay, technician and ready time beside its
   promise, and every other job that would move. Nothing moves until the service manager
   presses "Move it up". Nobody else can.
10. The item is worked out again when the clock moves or another part is received, and goes
    away when the job can no longer finish sooner, has started, or the plan has changed.
11. "Move it up" works the move out again from the present moment and applies it. The
    technicians it moves are told, in place of what they had not seen yet. A message for the
    job's customer that has not been given yet is replaced by one with the new time, or closed
    when the car is now ready by its promise. A customer who was already told a later time is
    the service manager's to tell again, in fixed wording. The log keeps who moved it.
12. If the job can no longer finish sooner when the button is pressed, nothing changes (409).

## API

`POST /api/jobs/{ro}/move-up`, service manager only, answers `{day, moved}`. `GET /api/roles`
carries items of kind `move_up` in the service manager's list, with `start_min`, `end_min`,
`was_end_min` and `moves`. The log gains `moved_up`. A new table `early_offers` holds the item
between the receipt and the answer.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 4: "an hour late" and "delayed 45 minutes" read as the due time plus the length, by the rules and from a model that answers with the old time | `test_a_delay_given_as_a_length` |
| A2 | Rule 2: "in an hour" counts from now | `test_in_an_hour_counts_from_now` |
| A3 | Rule 3: a length with no word for late gives no new time | `test_a_length_alone_is_not_a_delay` |
| A4 | Rule 5: a note with a new clock time and no repair order reads as the one ordered part it names | `test_a_new_time_with_no_repair_order` |
| A5 | Rule 5: two ordered parts that fit come back unclear; the number, or the technician who wrote it, picks one | `test_two_parts_that_fit_ask_for_the_number` |
| A6 | Rule 6: the 112 test notes read exactly as before | `tests/test_intake.py` (the published scores) |
| A7 | Rules 7, 9: a part received before its job starts puts "Part came early" on the service manager's list and moves nothing | `test_an_early_part_is_offered_not_applied` |
| A8 | Rules 7, 8, 11: "Move it up" puts the job where it can finish soonest, moves no other job later, tells the technicians and is kept in the log | `test_move_it_up` |
| A9 | Rules 9, 12: a technician and the parts counter are refused; pressing it twice changes nothing | `test_who_may_move_it_up` |
| A10 | Rule 10: the item goes away once the clock reaches the job's planned start | `test_the_offer_goes_when_it_is_no_use` |
| A11 | Rule 11: an untold customer message is closed when the car is ready by its promise again | `test_the_customer_message_follows_the_move` |
| A12 | Rules 7, 8: a car waiting in its bay goes on in that bay as soon as its part is in, and a part ordered ahead is not offered | `test_a_car_waiting_in_its_bay_goes_on_early` |
| M1 | Rules 5, 9, 11 on screen as the parts counter, the service manager and the technician | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 7 Dec 2026, locally in the app's browser pane, on the demo day at 10:30 with the
gasket kit for RO-1013 on its way from the local vendor, due 11:30. A1 to A12 pass.

- Rules 1, 4: "vendor called, gasket kit will be an hour late" was read by the model in use as
  arriving 12:30. Before, the same model answered 11:30.
- Rules 3, 5: with the provider too busy to answer, the rules read "local vendor says the gasket
  kit comes at 12:30 now" as RO-1013's kit arriving 12:30, and "gasket kit for 1013 delayed 45
  minutes" as 12:15. Both came back unclear before.
- Rule 6: all 112 test notes and the 20 hostile notes were read before and after the change and
  compared. Two outside notes differ, and both were unclear before: one still is, with a better
  reason, and one now reads right. The rules' score on the outside notes is 33 of 40, from 32.
  No rule was written with those notes in view.
- Rules 7 to 11 (M1): the parts counter pressed "It is here" at 10:30. The service manager's
  list opened with "Part came early · RO-1013 · can start 10:30": Bay 7 with Pooja, ready 13:30
  and not 14:30, RO-1024 back to Bay 4 at 11:20. "Move it up" put both jobs there, the count of
  missed promises went from 1 to 0, the message for the customer left the list, and Pooja's
  page showed "Start job" for RO-1013 with the new time. The log says who moved it.
- Rule 8 at 375 px: with the car already on the lift at 11:00 and held until 12:00, the item
  read "work can go on at 11:00 with Pooja ... No other job moves."

On the live site after the push on 7 Dec 2026, on a day of its own at 10:30: the provider was
busy or gave no reading for all three notes, and the rules read "will be an hour late" as
12:30, "comes at 12:30 now" as 12:30 and "delayed 45 minutes" as 12:15. With the kit marked in
at 10:30 the job stayed at 11:30 and the service manager's list carried "RO-1013 · can start
10:30" with RO-1024 moving back to Bay 4. The parts counter and the technician were refused
(403). The service manager's "Move it up" put RO-1013 in Bay 7 at 10:30 with Pooja, ready
13:30 against a promise of 14:00; a second press answered 409 and changed nothing; the log
named who moved it, Pooja's notice gave the new time, and she could start the job.

Not done: the item is not worked out again after a change to the plan other than the clock or a
receipt (a new order, a stock count, another plan approved); it is hidden until the next of
those two. The parts counter and the technician are not told that an early part is waiting on
the service manager.
