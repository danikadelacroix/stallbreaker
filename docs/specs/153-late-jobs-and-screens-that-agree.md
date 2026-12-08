# 153 Late jobs, screens that agree, less to read

**Status:** Built · **Owner:** Anushka · **Depends on:** 139, 141, 145, 147, 151, 152

## Why

Spec 152 keeps a job without its part waiting after its planned time. Three things did not
follow it. Such a job could not be reported or planned once its planned end had passed: the
answer was "already finished". Customers and parts of Today still read the plan's times, so
they disagreed with the promise counts. And the service manager was shown nothing to do while
a job waited, because nobody had reported it. A review of the screens also found text that
explains the app instead of helping the person using it.

## Rules

1. A job past its planned end that is still short of a part can be reported and planned. Only
   a job that had its parts, or that somebody marked done, is finished.
2. The service manager can plan a missing part on a job its technician has started, without
   waiting for the technician to report it. It is planned as a job under way.
3. A job that has waited for a part past its planned start, with none ordered and no report, is
   on the service manager's list as "Waiting for a part", with since when. The technician can
   still report it. It is no longer listed under "Not reported yet".
4. Late in the day the screens agree. Customers counts a car still waiting as late and gives
   the earliest it could be ready from now. On Today each such promise says it needs a plan
   from the service manager, the job shows in its bay as waiting, "At risk" does not say every
   part is here, and "Promised next" leaves out promises already missed.
5. When a plan changes the source, the card to replace the part the first store was to lend is
   closed: that store lends nothing now.
6. Taking back "done" is refused while the same technician has another job under way.
7. When a job is marked done, its technician's unticked "Your plan changed" and "Your part is
   here" cards are closed.
8. A notice number too large to exist is refused with 422, not a server error.
9. The time control moves freely and sends the time once, when it is let go.
10. Screens say less. Removed: the sign-in footnote, the label and sentence on the clock chip,
    the explaining sentences in the share box, under the note box, on the sources table, on the
    board preview, on the parts check and on Stock. The sign-in picture shows the plan the day
    now gives (Sister store North, 11:10, 10 late minutes). "Engine" and "solver" are not said
    on screen.

11. When a plan changes the source, what the earlier order cost is no longer counted as spent
    in the day's sums on Activity.
12. A note that the wrong or a damaged part was delivered is not read as the part being here.
    Notes such as "customer will return in an hour", "did not answer in time" and "override
    the warning light" are read, not refused as instructions.
13. The morning line in the bell says only what the plan itself gives up, so it cannot disagree
    with Today later in the day.
14. On the technician's page: the heading is "Current job" while a job is under way; a job that
    cannot be started yet says when it starts or which job to finish first; "Done" pressed
    within five minutes of "Start", before the planned finish, asks once more.
15. When a job is marked done, a customer message nobody has given yet is closed with the
    technician's cards.
16. Below 1440 px the repair orders table leaves out Vehicle and the parts on order table
    leaves out "If it falls through", so neither is cut off.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1 at 13:35 for RO-1013, by the technician and by the service manager | `test_a_job_past_its_planned_end_can_be_reported_and_planned` |
| A2 | Rule 2 for RO-1004 at 10:35 | `test_a_started_job_can_be_planned_by_the_manager_first` |
| A3 | Rule 3 at 10:30, at 16:15 and in Lakeside | `test_a_waiting_job_is_the_managers_without_a_report` |
| A4 | Rule 4 at 16:15 | `test_the_screens_agree_late_in_the_day` |
| A5 | Rule 5 | `test_a_lent_part_is_not_replaced_once_the_plan_leaves_that_store` |
| A6 | Rule 6 | `test_taking_done_back_keeps_one_job_under_way` |
| A7 | Rule 7 | `test_a_finished_job_keeps_no_card_for_its_technician` |
| A8 | Rule 8 | `test_a_notice_number_too_large_is_refused_cleanly` |
| A9 | Rule 11 | `test_a_switched_source_is_not_counted_as_spent` |
| A10 | Rule 12 | `test_honest_notes_are_not_taken_for_instructions`, `test_a_wrong_part_delivered_is_not_the_part_being_here` |
| A11 | Rule 13 | `test_the_morning_line_does_not_promise_the_day` |

Rules 9, 10, 14 and 16 are checked in the browser.

## Out of scope

- The shop's clock running by itself.
- A seeded day where the fastest source is not the best one, and what the day's plans are
  compared with on Activity.
- The parts counter seeing every source's price and time before asking the vendor.
- "Running over" moving later jobs.
- The server error found only by long random sequences that move the clock back after a late
  order (two checks in the planner). Not reproduced in a short sequence.

## Where it stands

312 checks pass locally on 8 Dec 2026. Checked in the browser on the local build at 16:15:
Today lists the five waiting jobs under "Needs you", Today and Customers both count 5 late,
RO-1013 gets a plan, the top bar shows the time alone, and sign-in has no footnote. The time
control was checked by keyboard only, not by dragging. Rules 1 to 4 were checked again on the live
site the same day. Rules 14 and 16 were checked on the local build at 1280 px: both tables fit,
and a job that cannot be started yet says when it starts.
