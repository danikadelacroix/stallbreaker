# 125 The people a plan changes are told

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 004, 005, 103, 116, 122 · **Code:** `backend/notices.py`, `backend/roles.py`, `frontend/src/roles/`

## Why

When the service manager approves a plan, it changes other people's day, and two of them are
not properly told.

- The technician. A job moves to another bay or another time and the technician's screen simply
  shows the new numbers. If Pooja does not notice that RO-1013 is now in Bay 4 at 11:30, the plan
  fails on the shop floor however good it was.
- The customer. The plan already produces a draft message for each customer it makes late (103),
  but the message sits in the decision log. Nobody is asked to pass it on, and nobody can see
  whether it was.

A plan is not finished when it is approved. It is finished when the people it changes know.

## Rules

**The technician**

1. When a plan is approved, each technician whose job it moves gets a notice: which job, where and when it was, where and when it is now. For the job that was waiting on the part, the notice also says where the part comes from and when it arrives.
2. If a job goes to a different technician, both are told: the one who gets it, and the one who no longer has it.
3. The technician whose job stalled always gets a notice, even if the job keeps its bay and time, because the part and its arrival time are news.
4. A notice waits on that technician: it is first in their panel and counts in the rail (122). "Got it" marks it seen, with the time on the shop's clock.
5. The service manager can see which notices have not been seen yet, without their counting as the manager's own work, and the decision log shows who saw the plan and when.

**The customer**

6. When a plan is approved, each customer it newly makes late becomes "Tell the customer" in the service manager's panel, with the draft message of 103 as it was on the card, and who wrote it.
7. The manager can copy the message, and marks it "Told". The decision log shows that the customer was told and when. The app still sends nothing itself.

**When plans follow one another**

8. If a later plan moves the same job again before a notice was seen, the older notice is closed as replaced and the technician sees only the newest. The same holds for a customer who has not been told yet. A customer who was already told and whose time changes again is to be told again.
9. Resetting the day clears every notice. Reading notices changes nothing.

## API

| Method | Path | Returns |
|---|---|---|
| GET | `/api/roles` | The technician's and the manager's `todo` gain items of kind `plan_changed` and `tell_customer`, each with `notice_id`, `title` and `text`. A new list `unseen` holds the technicians' notices not seen yet, for the manager. |
| POST | `/api/notices/{id}/done` | Marks a notice seen, or a customer told, at the clock's time. `404` for a notice that does not exist. Doing it twice changes nothing. |
| GET | `/api/log` | Each approved plan gains `notices`: for each one its kind, repair order, who it is for, and when it was done. |

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3, 4: approving RO-1013's plan gives Pooja a notice with the old and new bay and time and the part's arrival, and Diya one for RO-1024; both count in the rail | `test_an_approved_plan_tells_the_technicians_it_moves` |
| A2 | Rule 4: "Got it" marks it seen at the clock's time and takes it off the technician's list | `test_got_it_marks_a_notice_seen` |
| A3 | Rules 6, 7: the customer of RO-1013 is the manager's to tell, with the message that was on the card; "Told" records it | `test_the_customer_is_the_managers_to_tell` |
| A4 | Rule 5: unseen notices are listed for the manager and not counted; the log shows who saw the plan and whether the customer was told | `test_the_manager_and_the_log_see_who_knows` |
| A5 | Rule 8: a second plan for the same job replaces the unseen notice and the untold message | `test_a_newer_plan_replaces_what_was_not_seen` |
| A6 | Rule 2: a job that changes hands tells both technicians | `test_a_job_that_changes_hands_tells_both` |
| A7 | Rule 9: a reset clears the notices; reading them changes nothing; an unknown notice is a 404 | `test_notices_are_cleared_by_a_reset_and_reading_changes_nothing` |
| A8 | Rules 4 to 7 in a browser, two screens | manual check, below |

## Manual check (3 Dec 2026, local, Chrome, with `openai/gpt-oss-120b` drafting the message)

- Service manager, after approving RO-1013's plan: the panel leads with "Do now · Tell the customer"
  for RO-1013, with the drafted message, "Copy the message", "Told" and who drafted it. Under "Not seen
  yet, not counted" it lists Pooja (RO-1013, Bay 4 at 11:30) and Diya (RO-1024, Bay 7 at 11:20). The rail
  shows 1 on the technician and 1 on the service manager.
- Technician, as Pooja: the panel leads with "Do now · Your plan changed": "RO-1013 water pump
  replacement moves from Bay 7 at 10:30 to Bay 4 at 11:30. The water pump gasket kit arrives 11:30 from
  Local vendor." After "Got it" nothing waits on her and her number leaves the rail.
- Service manager again: "Told" clears the item. The decision log reads "Who knows: Pooja (RO-1013) saw
  it 10:30 · Diya (RO-1024) has not seen it yet · customer of RO-1013 told 10:30".
- Phone width (375 px), as Diya: her notice and its "Got it" are on the first screen, and the page does
  not scroll sideways.
- A second stall the same morning (RO-1007) moved RO-1031 from Meera to Nisha: Nisha's notice says the
  job is now hers and Meera's says it is no longer hers (seen in the notices' text, not in a browser).

## Out of scope

Sending a text or an email to a customer. A push notification or a sound. A service advisor
as a fourth role (the service manager tells the customer here). The technician refusing a
change.
