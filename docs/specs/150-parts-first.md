# 150 Parts counter first for technician shortages

**Status:** Built · **Owner:** anjalirajputgithub · **Depends on:** 111, 122, 127, 141, 147 · **Code:** `backend/stalls.py`, `backend/roles.py`, `backend/app.py`, `frontend/src/roles/PartsView.tsx`

## Why

A technician's report used to go straight to the service manager, even when the answer was a
phone call to the usual vendor and nothing else in the day had to change. The parts counter is
the person who makes that call. The service manager should see only what needs a decision.

## Rules

1. A technician's missing-part report creates a task for the parts counter to check the local vendor. While that task is open, the report does not wait on the service manager or go into bulk Order Ahead.
2. The parts counter records whether the vendor can supply at the quoted price and lead time. The server checks the current spending limit and validates the resulting schedule before recording a confirmed order.
3. The parts counter can proceed only if no other assignment changes, no customer promise is newly missed or made worse, and the affected repair keeps its technician and bay. A job that has not started keeps its planned slot. A repair already under way may resume later within its promise.
4. A refusal, a manual request for guidance, unavailable vendor, excess spend, or a schedule exception sends the report to the manager with the reason. The manager uses the normal planning flow. An existing open plan cannot be replaced by this action.
5. The app records what the parts counter confirms. Supplier contact happens outside the app.
6. While the parts counter is checking, the row of steps stays on the plan step and says the
   parts counter has it. It does not say a plan was approved or that a part is on its way.
7. "Ask the manager" passes the report on and says only that. It does not record anything
   about the vendor's price or time.

## API

`POST /api/shortages/review` (parts counter only) takes `ro_id`, `part_id`, `answer`
(`confirmed`, `cannot_supply` or `different_quote`, which is "Ask the manager") and, with
`confirmed`, the quoted `cost` and `lead_minutes`. It answers `{ordered, reason, day}`. A
technician's report is kept with `review_reason`: empty while the parts counter has it, then
the reason it went to the service manager. Each part in `GET /api/day` gains `parts_review`.
`GET /api/roles` gains items of kind `review_shortage` in the parts counter's list. While a
report is with the parts counter, `POST /api/stalls` for it answers 409.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 4: a technician's report is the parts counter's, not the service manager's, and a refusal, a cost above the limit, "Ask the manager" or a delivery that would move a job sends it on with the reason | `test_technician_reports_go_to_parts_and_exceptions_go_to_manager` |
| A2 | Rule 4: a vendor that refused is left out of the service manager's plans | same test, `cannot_supply` |
| A3 | Rules 2, 3: a quote within the limit that moves nothing is recorded as a confirmed order, and the log says the parts counter decided | `test_parts_counter_can_record_safe_confirmed_vendor_order_without_manager` |
| M1 | Rules 1, 6 on screen as the technician, the parts counter and the service manager | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 7 Dec 2026, locally in the app's browser pane, Main Street at 10:30. A1 to A3 pass.

- Pooja reported the water pump gasket kit for RO-1013. Her job card read "The parts counter is
  checking the local vendor." The parts counter's list opened with "Check the local vendor"
  with $85 and 60 minutes filled in. The service manager's list was empty and "See the plans"
  was refused. The row of steps stood on the plan step, marked as the parts counter's turn.
- "Confirm quote and order" at $85 sent it to the service manager: "The local vendor costs more
  than the $50 spending limit. It needs a plan." The plans were then the usual two.
- At $40 with delivery in 0 minutes the order was recorded as confirmed with no service
  manager, and RO-1013 kept Bay 7 at 10:30. At $40 in 30 minutes it went to the service
  manager, since the job would have to move.
- For RO-1035, reported by its technician, a quote of $40 in 60 minutes was recorded: the job
  kept Bay 5 at 13:00, its technician was told, and the log named the parts counter.

Not done: only the local vendor is checked. A sister store that could lend the part for less
is not offered to the parts counter here; it is still found by "Order ahead" and by the
service manager's plans. With the shop's own figures the local vendor costs $85, above the
limit, so a report goes on to the service manager unless the quote that day is lower.
