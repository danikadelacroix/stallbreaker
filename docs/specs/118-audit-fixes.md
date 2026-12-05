# 118 Fixes from the prototype audit

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 004, 005, 109, 113, 115, 116, 117 · **Code:** `backend/stalls.py`, `backend/repo.py`, `backend/policy.py`, `shopcore.py`, `frontend/src/`

## Why

A release audit of commit `de31f4e` found ways the demo could mislead or dead-end. Four were fixed in
`b416423` (stale approvals after a reset, a dropped supplier's arrival, a second shortage, the storage write
race). This spec covers the rest that were confirmed: reports that vanish, jobs that finish without their
part, plans past closing time, a checker that misses an incomplete job, a walkthrough that dead-ends, a
technician's first action below the fold, notes lost on failure, numbers that mix two effects, and no CI.

## Rules

**Reports and approvals**

1. `POST /api/shortages` saves one observation per repair and part before planning. It accepts reports while any draft is open and returns the saved repair and part. A duplicate succeeds without creating another row or publishing another revision. For a visitor's day, a report is checked against the latest saved revision and can retry a competing storage write up to two times. Closing or recalculating a draft leaves its observation intact. The existing combined report-and-plan action still returns a draft and allows one current draft at a time during the role-view transition. Each draft has its own immutable ID. Approval requires the draft's plan revision and checks it against the current day. A reset, recalculation, or intervening plan change makes the old approval fail with 409.
2. When the server refuses or fails, nothing the person typed is lost: the note stays in the box with its reading.

**Physical progress**

3. A job whose part has been ordered and not received cannot progress to done. From its start time it shows as waiting for a part, and the part stays on the chase list, until someone records it as here or reports it missing.
4. After a source refuses, a car waiting in its bay keeps exactly the work it had left when it stopped, however long it has waited.

**Closing time**

5. The shop closes at 18:00. A plan may put work after closing, but then it names that as a reason it needs the manager ("runs past closing at 18:00: overtime or tomorrow"), and the board marks work after closing instead of drawing it off the edge.

**The checker**

6. For a car taken apart, the checker requires that the work left equals what the job had left when it stopped, that the work done so far is drawn in its bay, and that the bay is held from the stall until work resumes.
7. A day committed by approving plans passes the checker as a whole.

**The walkthrough and the first screen**

8. The demo walks in the order the work happens: the technician reports, the service manager approves, the parts counter follows up. The landing page and each start-here guide say the same, the role picker numbers its cards in that order (spec 128), and no step asks for something an earlier step has made impossible.
9. On a 375 × 667 phone, the technician's next job and its "Report missing" buttons are on the first screen.
10. The landing page's pictures of the product are links into the demo: whatever looks like a button in them opens the demo at that screen (spec 128 rule 5).

**Honest numbers and claims**

11. A comparison says what changed. The demo-day headline is the combined result of choosing the source and re-planning; the scheduler's own effect is shown with the source held fixed (the OEM: 375 to 210 late minutes).
12. The README says what was checked where, and no longer says nothing is deployed.

**Release checks**

13. Every push to GitHub runs the tests and builds the web app, including an API test of the three-role handoff.
14. A cold server copy starts from a seeded day shipped with the code, so the first visitor does not wait for seeding. A test keeps that file the same as a fresh seed.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1 | `test_reports_survive_draft_recalculation_and_dismissal`, `test_two_tabs_can_report_using_the_same_day_revision`, `test_report_retries_a_competing_saved_revision`, `test_report_stops_after_two_saved_revision_retries` |
| A2 | Rule 3 | `test_an_unreceived_part_keeps_the_job_waiting` |
| A3 | Rule 4 | `test_a_refusal_keeps_the_work_that_was_left`, `test_refusal_preserves_the_mechanics_other_work` |
| A4 | Rule 5 | `test_a_plan_past_closing_needs_the_manager` |
| A5 | Rule 6 | `test_the_checker_refuses_an_incomplete_stalled_job` |
| A6 | Rules 7, 13 | `test_the_three_role_handoff` |
| A7 | Rule 14 | `test_the_shipped_day_matches_a_fresh_seed` |
| M1 | Rule 2: a failed send keeps the note | manual, browser |
| M2 | Rule 8: following the landing steps from a fresh browser reaches the end without a refusal | manual, browser |
| M3 | Rule 9: the first "Report missing" starts within 667 px on a phone | manual, browser |
| M4 | Rules 10 to 12: the copy | review |

## Where it stands

A1 to A7 pass, and all 95 checks pass. In Chrome, locally: on a 375 × 667 phone the technician's first
"Report missing" starts 461 px down (it was 929); with the report request failing, the note stayed in the
box (M1, M3). Following the landing page's three steps from a fresh browser, technician, manager and parts
counter each went through with no refusal (M2). A plan from the OEM at 13:00 named "work runs past closing
at 18:00" among its reasons, and the board marked RO-1017's work after closing. A refusal after a long
wait never reproduced as a server error; the engine computes remaining work from the end of the job, and
A3 now guards it. Fixing rule 3 changed when a job counts as under way, so the note reader now asks
whether the job is past its start without its part, not whether it is labelled in progress.

## Out of scope

Optimising several stalls at once. Locks per visitor instead of one lock (measure load first). Sign-in
and roles enforced by the server. Sharing a day across devices.
