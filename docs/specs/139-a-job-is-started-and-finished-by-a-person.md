# 139 A job is started and finished by a person

**Status:** Built · **Owner:** anjalirajputgithub · **Depends on:** 116, 132, 136, 138 · **Code:** `backend/marks.py`, `backend/repo.py`, `backend/today.py`, `backend/technicians.py`, `frontend/src/roles/TechnicianView.tsx`

## Why

"In progress" and "done" came from the clock passing a job's planned times. Nobody said so. A job
that ran long was shown as done at its planned end, its customer as ready, and its technician as
on the next job. The technician is the one who knows, and had no way to say it: their screen
could report a missing part and nothing else.

## Rules

**Saying it**

1. The technician on a job, or the service manager, can say that the job has started and that it
   is done. Each is kept once, with the time on the shop's clock and who said it. Saying it again
   changes nothing.
2. A job can be started from its planned start time, not before, and only when it is not waiting
   for a part: every part it needs is on the shelf or has been received. A job that cannot be
   started yet is refused (409) with the reason.
   If a concurrent save wins, reload the day and validate the start again. The technician can
   switch demo roles or sign out once the pending action has finished.
3. Done needs a start. It can come before the planned end or after it.

**What it changes**

4. A job marked done is done from that minute, also before its planned end. Its customer's car
   is ready from then.
5. A job that was started and is not done is in progress, also after its planned end. It is then
   running over, by the minutes since that planned end. A started job that stops for a part is
   waiting for a part, as before (118).
6. A job nobody has marked follows the plan, as before: the day still reads right in a shop
   where nobody taps. One exception: while a technician's started job runs over, their later jobs
   have not started, whatever the clock says.
7. A promise counts as late when the job was finished after it, or is still running after it.
   A job running over that can still make its promise is at risk.
8. A new plan does not move a job that has been started.

**Where it shows**

9. On the technician's page the next job has one large button: "Start job", then "Done". The
   buttons on a part are real buttons, at least 44 px high. A part that is on order offers only
   "It is here".
10. Today's "Promises to watch" lists a job running over and by how much. The Technicians page
    shows that technician as running over, with the minutes. The Repair orders table says so on
    the job.
11. The log keeps each start and each finish with who said it, and the Activity page lists them.

## API

`POST /api/jobs/{ro_id}/start` and `POST /api/jobs/{ro_id}/done` answer `{day}`. The technician on
the job or the service manager only (403 otherwise). Each order in the day gains `started_min`,
`done_min` and `over_min`. The log gains `job_started` and `job_done` with `{ro_id, technician, by}`;
`job_done` also has `planned_end_min`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3, 4, 11: a technician starts their running job and finishes it before its planned end; it is done from that minute and the log names them | `test_a_job_is_started_and_finished_by_its_technician` |
| A2 | Rules 2, 3: a job that starts later, a job short of a part and a job never started are each refused, and nothing is kept | `test_start_waits_for_its_time_and_its_parts` |
| A3 | Rule 1: another technician and the parts counter are refused; the service manager is not | `test_only_the_jobs_technician_or_the_manager_marks_it` |
| A4 | Rules 5, 6, 7, 10: past its planned end a started job is still in progress and running over, Today and Technicians say so, and the technician's next job has not started; once done, the next job follows the plan again | `test_a_started_job_runs_over_until_it_is_done` |
| A5 | Rule 6: with no marks every job follows the plan | `test_unmarked_jobs_follow_the_plan` |
| A6 | Rule 8: a job started in the minute it was planned for is fixed for the next plan | `test_a_started_job_is_not_moved_by_a_new_plan` |
| A7 | Rule 4: a customer whose job was finished early is ready from that minute | `test_a_finished_job_makes_the_car_ready` |
| A8 | Rule 1: the start is saved once when another worker saves a day revision first | `test_start_is_saved_when_another_worker_saves_first` |
| M1 | Rules 9, 10: Start and Done as Pooja at 375 px, and "running over" as the service manager at 1440 px | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A7 pass. M1, at 375 px as Sana:
RO-1026 shows "Ready to start" and a full-width "Start job"; after the tap it shows "Done" and
"Started 10:30". With the clock at 11:05 her card reads "Running over" and "Started 10:30 · 20
min past the planned finish". At 1440 px as the service manager, Today lists RO-1026 under
"Promises to watch" as at risk with "Running 20 min over its planned finish of 10:45", Bay 1
reads "Sana · running over", and Technicians shows Sana as "Running over". After "Done" the
Activity page reads "RO-1026: done, said Sana Qureshi, 20 min past the planned finish" above
"started, said Sana Qureshi", and her next job is in progress again. Not checked: the "Running
over" badge in the Repair orders table, the dark theme, a real phone, and the live site. B1:
`npm run build` passes.

A started job that then loses a part after its planned end is not handled: the report is refused
as "already finished". It is the planner's view of time (see Out of scope).

On the live site, 6 Dec 2026, after the push, in the dark theme at 1440 px: with the clock at
11:30 Pooja's RO-1013 read "Ready to start"; "Start job" turned it to "In progress" and "Started
11:30", and "Done" to "RO-1013 is marked done." with the job under "Done today".

## Out of scope

Starting a job early. Taking a mark back. Re-planning from what actually happened: a job running
over is shown to the service manager, who decides; the plan does not change by itself, and the
planner still takes a job past its planned end as finished.
