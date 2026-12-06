# 141 The parts counter's day

**Status:** Draft · **Owner:** danikadelacroix · **Depends on:** 113, 116, 125, 133, 138 · **Code:** `backend/stalls.py`, `backend/stock.py`, `backend/precheck.py`, `backend/notices.py`, `frontend/src/roles/PartsView.tsx`, `frontend/src/StockPage.tsx`

## Why

The parts counter could record what a source said about one part at a time, and nothing else.
A delivery brings several parts at once. A shelf count that is wrong could not be put right, so
every shortage the app showed rested on numbers nobody could correct. When a plan moved an order
to another source, cancelling the old one was a line in the log that reached nobody. And the
README said parts are ordered ahead "within the spending limit" when no limit was checked.

## Rules

**A delivery**

1. The parts counter, or the service manager, marks several ordered parts as here in one step.
   Each is recorded as if it had been marked alone (113, 127), with who marked it. If one of
   them cannot be recorded, none is.

**The shelf count**

2. The parts counter, or the service manager, corrects how many of a part are on the shelf: a
   whole number from 0 to 999. The log keeps the count before and after, and who counted.
3. Shortages follow at once: they are worked out from the shelf and the day's jobs (133), so a
   lower count can leave a job short and a higher one can clear it. A plan drafted before the
   count is drafted again.
4. The Stock page says when each part was last counted. A part nobody corrected carries the
   time of the morning count.

**Who is waiting**

5. Each ordered part shows whose job it is for, the bay, and whether the car is already apart.

**The old order**

6. When an approved plan moves a part to another source, cancelling the request with the old
   source waits on the parts counter, with a "Cancelled" button. Only the parts counter marks
   it. The decision in the log shows whether it was done.

**Ordering ahead within the limit**

7. A part that can arrive before its job starts is ordered ahead by the parts counter only if
   it costs no more than the spending limit (`policy.SPEND_LIMIT`, $50). One that costs more
   waits on the service manager, who can order it. The parts check shows which is which.
8. The Parts on order page shows how many parts were ordered today and what they cost.

**Smaller things**

9. The parts counter's bell hears when someone else says a part is here.
10. The parts counter's note box takes a missing-part note, as its job drawer already does, and
    sends it to the service manager. News that needs a new plan waits while the service manager
    is deciding another one, and the box says so.

## API

- `POST /api/requests/receive` with `{items: [{ro_id, part_id, request_id, request_revision}]}`
  (1 to 20): the parts counter or the service manager. Answers `{day}`.
- `POST /api/stock/count` with `{part_id, on_hand}`: the same two. Answers `{stock}`. Each part
  in `/api/stock` gains `counted_min`. The log gains `stock_counted` with
  `{part_id, part, was, now, by}`.
- A notice of kind `cancel_order`, in the parts counter's to-do list with `notice_id`.
- `/api/precheck`: each `fix` gains `over_limit`; the answer gains `over_limit`,
  `over_limit_cost`, `spend_limit`, `ordered_today` and `spent_today`. `fixable_without_replan`
  and `fix_cost` count only fixes within the limit.
- `POST /api/precheck/order` takes `{above_limit: true}` from the service manager to order the
  fixes above the limit; without it, the fixes within the limit are ordered.
- The service manager's to-do list gains kind `approve_spend` with `count` and `cost`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1: two ordered parts are marked here in one request, each logged with who marked it; a technician is refused; a request that is not current keeps nothing | `test_a_delivery_is_marked_in_one_step` |
| A2 | Rules 2, 3, 4: a higher count clears a shortage, is logged with before, after and who, and the part says when it was counted; the same count again changes nothing | `test_a_count_is_corrected_and_shortages_follow` |
| A3 | Rules 2, 3: a count of zero leaves a job short; a technician, an unknown part and a count out of range are refused | `test_a_lower_count_leaves_a_job_short` |
| A4 | Rule 6: after a plan moves a part to another source the parts counter is asked to cancel the old request, only the parts counter marks it, and the log shows it done | `test_the_old_request_is_the_parts_counters_to_cancel` |
| A5 | Rule 7: with every fix above the limit the parts counter orders nothing and cannot order above it; the service manager is asked, orders them, and is named in the log | `test_ordering_ahead_stays_within_the_limit` |
| A6 | Rules 7, 8: on the demo day every fix is within the limit, and the parts check counts what was ordered today and what it cost | `test_the_parts_check_counts_todays_spend` |
| A7 | Rule 9: the parts counter hears a technician's "it is here", not its own | `test_the_parts_counter_hears_a_part_arrive` |
| M1 | Rules 1, 4, 5, 10: as the parts counter at 1440 px mark two parts in, correct a count on Stock, and read who is waiting | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Out of scope

Deliveries scanned from a packing slip. Counting a sister store's shelf. Returning a part.
Changing the spending limit from the screen.
