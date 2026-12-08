# 152 The clock does not do the work

**Status:** Built · **Owner:** anjalirajputgithub · **Depends on:** 118, 132, 139, 140, 147 · **Code:** `backend/repo.py`, `backend/today.py`, `backend/marks.py`, `frontend/src/IntakePanel.tsx`

## Why

A job nobody marks is taken to follow the plan (spec 139). That is right for a job that has
its parts. It was also applied to a job with no part on any shelf and nothing ordered: when
the clock passed its planned time the job turned "in progress", then "done", and its promise
counted as kept. Move the clock to the afternoon and Today read "None late" over cars nobody
could have worked on.

Three smaller things from the same review are fixed here too.

## Rules

1. A job that is short of a part (on no shelf and not ordered, or ordered and not received, or
   reported missing) does not get past its planned start by the clock. It reads "waiting for a
   part" until the part is here. It stays short after its planned time has passed.
2. Once such a job is past its planned start, the whole job is still to do. If it can no longer
   be finished by its promise, the promise is late, and Today says since when it has waited and
   for which part.
3. A job somebody marked done is done, as before.
4. A technician has one job under way at a time. Starting a second one is refused with the
   number of the job to finish first.
5. A note that could not be read is not answered with "add the repair order number" unless the
   reason is that several jobs or orders fit. The person is told to say it another way.
6. When the AI reader is in use and the rules read a note instead, the reading says so.

## Not in this spec

Whether a technician's taps or the plan is the truth for a job that has its parts (the review's
A4) is still both: unmarked jobs follow the plan. An overdue part still does not move its job
on the board by itself; the service manager re-plans it.

## Acceptance checks

`tests/test_clock.py`, and `test_lakesides_day_is_sound` for the missed start and promised finish.

## Where it stands

Checked on the seeded day by moving the clock to 11:20 and 16:15 on 8 Dec 2026, locally and on
the live site. Lakeside's seeded day now opens with RO-2006 waiting and its promise late: it
was scheduled to start at 09:30 with no belt tensioner on any shelf. The customer was promised
12:15. Today labels the promise as late and explains the wait from 09:30.
