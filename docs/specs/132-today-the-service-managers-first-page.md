# 132 Today: the service manager's first page

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 002, 113, 119, 122, 130 · **Code:** `backend/today.py`, `frontend/src/TodayPage.tsx`, `frontend/src/pages.css`

## Why

The service manager signs in and lands on the schedule board. The board answers "who is where",
but not the first questions of the day: how many promises are safe, what is stuck, what is on its
way, which bays are free. Those were one line of small text above the board.

## Rules

1. Today is the service manager's first page and the one that opens after signing in. Schedule,
   Repair orders and Activity follow it in the sidebar. What waits on the manager, with its
   buttons, stays on Schedule, and the sidebar count stays there too. The page opens with a
   greeting by first name, the number of repair orders and the shop's time.
2. Four numbers lead the page: promises on time out of all of today's, promises at risk, jobs
   waiting for a part right now, and parts on the way with the next arrival time.
3. Every repair order is in exactly one of three groups. **Late**: its planned finish is after its
   promise. **At risk**: not late and not done, but it is short of a part nobody has ordered yet, or
   an ordered part needs chasing. **On time**: every other order.
4. A bar shows the day's work: done, in progress, waiting for a part and still to start.
5. "Needs you" lists what waits on the manager, each line opening Schedule where it is done. When
   nothing waits it says so in one line.
6. "Bays now" shows every bay as Working (with the order, the technician and when it ends),
   Waiting (a car stopped in the bay for its part, with when the part is due) or Free (with what
   comes next and when).
7. "Parts on the way" lists each ordered part that is not here yet: the order, the part, the
   source, when it is due, and whether the source has confirmed it. A part to chase is marked.
8. "Promised next" lists the next six orders by promise time that are not done, each marked on
   time, at risk or late, with its customer.
9. "Promises to watch" lists every order that is late or at risk, late first and then by promise
   time, each with its customer and one line saying why: the planned finish against the promise, a
   part nobody has ordered, a part reported missing, or a source to chase.
10. The page reads the day and changes nothing. It refreshes with the other screens.

## API

`GET /api/today` gives:

- `now_min`
- `promises`: `{total, on_time, at_risk, late}`; the three add up to `total`.
- `work`: `{done, in_progress, waiting_for_part, to_start}`; they add up to the number of orders.
- `bays`: one per bay, `{id, name, kind, state, ro_id, description, technician, until_min, next}`,
  with `state` `working`, `waiting_for_part` or `free`, and `next` `{ro_id, start_min}` or null.
- `parts_on_the_way`: `[{ro_id, part_name, source_name, arrives_min, state, chase}]`, soonest first.
- `parts_spend`: what today's ordered parts cost in all.
- `watch`: every order that is not on time, `{ro_id, customer, vehicle, description, promise_min,
  end_min, state, why}`, late first and then by promise.
- `due_next`: up to six of `{ro_id, customer, vehicle, description, promise_min, end_min, state}`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 2, 3: on the demo day at 10:30, 40 promises: 35 on time, 5 at risk, none late; the groups add up | `test_the_morning_numbers` |
| A2 | Rule 3: ordering ahead takes three orders out of "at risk"; approving the plan for RO-1013 makes it late and leaves one at risk; through a stall every order is in the group the rule gives | `test_at_risk_follows_what_is_ordered_and_planned`, `test_the_groups_match_the_rule_through_a_stall` |
| A3 | Rule 4: the work numbers match the day's and add up to 40 | `test_the_morning_numbers` |
| A4 | Rule 6: ten bays; as many are working as there are jobs in progress; a free bay names what comes next; a car stopped in its bay shows as waiting for a part | `test_bays_now`, `test_a_stalled_car_holds_its_bay` |
| A5 | Rule 7: nothing on the way in the morning; after ordering ahead, three parts, soonest first, and the spend is $45 | `test_parts_on_the_way` |
| A6 | Rule 8: six orders, none done, in promise order, each in the group rule 3 puts it in | `test_promised_next` |
| A7 | Rule 10: asking for the page changes nothing | `test_today_changes_nothing` |
| A8 | Rule 9: five orders to watch in the morning, in promise order, RO-1013's line naming its gasket kit; after ordering ahead and approving the plan, RO-1013 is first and late with its promise in the line, and the list is as long as at risk plus late | `test_the_promises_to_watch_say_why` |
| M1 | Rules 1, 2, 4 to 9: the page at 1440, 1280 and 375 px in both themes | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A8 pass. M1: the page at 1440,
1280 and 375 px in both themes, with no sideways scroll; at 1280 px the bays are four to a row,
on a phone two. One stall was walked through: Pooja reports RO-1013's gasket kit, and
Today shows one job waiting for a part ("RO-1013 in Bay 7"), Bay 7 as Waiting and one line under
"Needs you"; after the plan is approved on Schedule it shows one promise late, four at risk, one
part on the way and "$85 today", with RO-1013 first under "Promises to watch". `/demo/manager`
opens Today. The same stall on the live site gave the same numbers. B1: `npm run build` passes.

## Out of scope

Numbers over more than one day. What re-planning saved is spec 137, whose band sits under the
four numbers once a plan is approved, and the page per technician is spec 136.
