# 136 Technicians: who is on what, and who is free

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 002, 109, 129, 130 · **Code:** `backend/technicians.py`, `frontend/src/TechniciansPage.tsx`

## Why

The board shows each technician's jobs as bars in a row. It does not say who is free right now,
who is stuck waiting for a part, how full each person's day is, or who has room for one more job.

## Rules

1. Technicians is the service manager's fifth page, after Customers (135).
2. One row per technician: their name and skills, what they are doing now, their day as a bar
   from opening to closing with the time now marked, and their numbers.
3. Now is one of three. **Working**: the order, the job, the bay and until when. **Waiting for a
   part**: their job is stopped in front of them and no plan has moved it yet. **Free**: until
   their next job, which is named, or for the rest of the day.
4. The bar shows every stretch of the technician's work: done, under way, stopped for a part and
   still to come. A job the plan finishes after its promise is marked late.
5. The numbers are jobs done out of jobs today, the hours of work planned, and the free time left
   between now and closing.
6. Three counts lead the page: working, waiting for a part and free. They add up to the number
   of technicians.
7. Work a technician did on a job before it stopped for a part stays theirs, also when the rest
   of the job goes to someone else. A car waiting in a bay for its part takes no technician's time.
8. The page reads the day and changes nothing. It refreshes with the other screens.

## API

`GET /api/technicians` gives `now_min`, `closes_min`, `counts` `{working, waiting_for_part, free}`
and `technicians`, one per technician in the day's order:

- `id`, `name`, `skills`
- `state` (`working`, `waiting_for_part` or `free`)
- `current`: `{ro_id, description, bay, until_min}` or null
- `next`: `{ro_id, description, bay, start_min}` or null
- `jobs_total`, `jobs_done`, `booked_min`, `free_min`, `late` (how many of their jobs are late)
- `blocks`: `[{ro_id, description, bay, start_min, end_min, kind, late}]` in time order, with
  `kind` `done`, `working`, `waiting_for_part` or `to_come`

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 2, 6: ten technicians, once each, with full names and skills; the counts add up to ten | `test_every_technician_once` |
| A2 | Rule 3: on the demo day at 10:30 as many are working as there are jobs in progress, each on the order the day gives them; Pooja is free with RO-1013 next | `test_who_is_working_now` |
| A3 | Rules 4, 5: each technician's blocks are in time order, do not overlap and add up to their planned minutes; their jobs are the day's | `test_a_day_adds_up` |
| A4 | Rule 5: free time is what is left between now and closing outside the blocks | `test_free_time_is_what_is_left` |
| A5 | Rules 3, 7: when RO-1013 stops at 11:00, Pooja is waiting for a part; once a plan holds the car in its bay, the work she did is a done block and she is free until the job goes on | `test_a_stalled_technician` |
| A6 | Rule 8: asking for the page changes nothing | `test_technicians_changes_nothing` |
| M1 | Rules 1 to 6: the page at 1440, 1280 and 375 px in both themes, in the morning and through one stall | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A6 pass. M1: at 10:30 the three
counts read Working 6 of 10, Waiting for a part 0 and Free 4, and each row has the name, the
skills, what the person is on, the day as a bar with the time now marked, and the numbers. When
RO-1013 was reported short Pooja Rao read "Waiting for a part", her job turned orange on the bar
and the count read 1. After the plan was approved she was free again with "Next: RO-1013 at 11:30
· Bay 4", the job underlined in red on the bar and "1 late" beside her numbers. Seen at 1440 and
1280 px in both themes; below 1180 px the numbers move under the row, and at 375 px each
technician is a card with the bar under the name and nothing scrolls sideways. B1: `npm run build`
passes.

## Out of scope

Moving a job to another technician from this page, breaks and shifts, overtime, and technicians
on other days.
