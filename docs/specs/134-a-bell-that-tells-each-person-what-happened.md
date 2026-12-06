# 134 A bell that tells each person what happened

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 122, 125, 130 · **Code:** `backend/feed.py`, `frontend/src/roles/Shell.tsx`, `frontend/src/LogPanel.tsx`

## Why

The bell lists what waits on the person, which the sidebar count and the panel already show. What
nobody is told is what just happened: a part was reported missing, a plan was approved, a part
came in. The service manager can read the Activity page; a technician and the parts counter have
nowhere to look.

## Rules

1. The bell opens a list of what has happened today that concerns the person signed in, newest
   first. Each line has its time and opens the page it is about.
2. The number on the bell is how many lines the person has not seen. Opening the bell marks them
   seen. It is kept on this browser, per person, and starts again when the day is reset. A line
   about the person's own action (the manager approving a plan, the parts counter ordering ahead)
   is listed but never counted.
3. When something waits on the person, the list starts with one line saying how many, which opens
   the page where it is done (130 rule 8). The count of what waits stays in the sidebar.
4. The service manager is told: the morning plan, a part reported missing and whose job it is,
   parts ordered ahead, a plan approved, a source confirming, a part arriving, and a late part's
   new time. A report names the job's technician and not who reported it, because the parts
   counter can report a part missing too.
5. The parts counter is told: the morning plan, a part reported missing, each order a plan placed
   or moved (with the source and when it is due), and parts ordered ahead.
6. A technician is told: the morning plan with how many jobs they have, each change of plan for
   their own jobs (125), and their part arriving. They are told nothing about other technicians'
   jobs.
7. A report of a missing part is written to the day's log with the time, the order, the part and
   whose job it is, so the Activity page shows it too.
8. The list is read from the day. Asking for it changes nothing.

## API

`GET /api/feed?role=manager|technician|parts&technician=<id>` gives `{epoch, items}`. `epoch`
changes when the day is reset. Each item is `{id, at_min, kind, ro_id, text, page}`; `page` is one
of `today`, `schedule`, `activity`, `jobs`, `parts`. `kind` is one of `morning_plan`,
`shortage_reported`, `parts_ordered_ahead`, `plan_approved`, `order_placed`, `order_moved`,
`part_confirmed`, `part_received`, `part_late`, `plan_changed`. A technician's list needs
`technician`; without it the answer is 422, and for a name not on the day 404. Since 138 the list
is the caller's own: the parameters are optional and must name the caller. `GET /api/log`
gains entries of kind `shortage_reported` with `{ro_id, part, technician}`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 4, 5, 6: in the morning each person has one line, the morning plan; a technician's says how many jobs they have | `test_the_morning_has_one_line_each` |
| A2 | Rules 4, 5, 6, 7: when Pooja reports RO-1013's gasket kit, the manager and the parts counter are told who and what, Pooja and Meera are not, and the log has the report | `test_a_report_reaches_the_manager_and_the_counter` |
| A3 | Rules 5, 6: when the plan is approved, the parts counter is told the source and the time, the technicians it moves are told their change, and a technician it does not move is told nothing | `test_an_approved_plan_reaches_the_people_it_changes` |
| A4 | Rules 4, 6: when the part comes in, the manager and the job's technician are told | `test_a_part_arriving_is_told` |
| A5 | Rule 1: the list is newest first and every line names a page | `test_newest_first_with_a_page` |
| A6 | Rule 2: a reset changes the epoch and the list starts again | `test_a_reset_starts_the_list_again` |
| A7 | Rule 8: asking for the list changes nothing | `test_the_feed_changes_nothing` |
| A8 | A role that does not exist is refused | `test_an_unknown_role_is_refused` |
| M1 | Rules 1, 2, 3: the bell for each of the three people through one stall, at 1440 and 375 px | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane, through one stall. A1 to A8 pass. M1,
at 1440 px: after Pooja's report the service manager's bell shows one new line, opens with "1
thing waits on you" and lists "Reported missing" above "Plan ready"; after approving, the bell
lists the approval without counting it. The parts counter's bell lists the new order, the report
and the morning plan. Pooja's bell lists "Your plan changed". "Reset day" brings every bell back
to one new line. At 375 px the parts counter's bell opens inside the screen, with what waits
as its first line. The technician's bell was not opened at 375 px. The same stall on the live
site gave the service manager and the parts counter the same lines, and "Reset day" there brought
the bell back to one new line. B1: `npm run build` passes.

## Out of scope

Sounds, push notifications outside the app, a read state shared between devices, and telling a
person about their own action a second time.
