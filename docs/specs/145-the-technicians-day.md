# 145 The technician's day: take it back, say more, see it all

**Status:** Built · **Owner:** anjalirajputgithub · **Depends on:** 125, 138, 139, 140, 143 · **Code:** `backend/marks.py`, `backend/notices.py`, `backend/app.py`, `frontend/src/roles/TechnicianView.tsx`, `frontend/src/DayStrip.tsx`, `frontend/src/DemoClock.tsx`

## Why

A technician works with full hands on a small screen. A tap on Start or Done could not be taken
back, and the same went for "Got it", "Told" and "Seen". The only thing a technician could say
with one tap was that a part was missing: being stuck, running over, finding more work or
needing the customer's word all had to be typed. And the page showed one job at a time, never
the shape of the day.

## Rules

**Take it back**

1. A job marked started can be unmarked, and a job marked done can be marked not done, by the
   technician on it or the service manager, until the shop's clock is 5 minutes past the mark.
   After that it stands (409).
2. A start cannot be taken back once the job is done: the done is taken back first.
3. Taking a mark back is kept in the log with who did it. The plan does not change. A draft
   plan that a start closed stays closed and is drafted again when asked for.
4. A notice marked by mistake ("Got it", "Told", "Seen", "Cancelled") can be opened again by
   the person it was for, within the same 5 minutes.
5. "Reset day" asks once more before it clears the day.

**Say more than "a part is missing"**

6. On an open job of their own, a technician can send the service manager one of four things
   with one tap: "I need help", "Running over" by 15, 30 or 60 minutes, "Found more work", and
   "Need the customer's OK". The last two may carry one line of words.
7. Each reaches the service manager, and only the service manager, as an item to mark seen. It
   names the technician and the job. "I need help" is listed before the others, and all four
   before plain notes.
8. Sending the same thing again for the same job replaces the one not yet seen. The sender can
   undo a flag within five shop minutes while it is waiting to be seen. The withdrawal is kept
   in Activity and the flag leaves the manager’s waiting list.
9. The line of words is checked as a note is (spec 143). A job that is not the technician's, or
   is done, is refused.
10. None of the four changes the plan or a promise. They tell a person, who decides.

**My day**

11. The technician's page opens with their day as one strip: each job a block from its planned
    start to its planned end, with the line for now, in the same colours the service manager's
    Technicians page uses, and under it how many jobs are done and the next thing due.

## API

`POST /api/jobs/{ro}/start/undo` and `POST /api/jobs/{ro}/done/undo` answer `{day}`.
`POST /api/notices/{id}/undo` answers `{ok}`.
`POST /api/notes/flag` with `{ro_id, what: "help" | "over" | "more_work" | "customer_ok", minutes?, text?}`
answers `{notice_id}`. `POST /api/notes/flag/{id}/undo` answers `{ok}` for the sender.
The log gains `job_start_undone`, `job_done_undone`, `flag_sent` and `flag_withdrawn`.
In `GET /api/roles` the service manager's list carries items of kind `flag` with `what`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3: a start is taken back within 5 minutes, the job is as it was before, and the log says who | `test_a_start_can_be_taken_back` |
| A2 | Rules 1, 2: a done is taken back within 5 minutes; a start cannot be while the job is done | `test_a_done_can_be_taken_back` |
| A3 | Rule 1: after 5 minutes neither can be taken back, and nothing changes | `test_after_five_minutes_a_mark_stands` |
| A4 | Rule 1: another technician and the parts counter are refused; the service manager is not | `test_who_may_take_a_mark_back` |
| A5 | Rule 4: a notice marked by mistake is opened again by its person within 5 minutes, and by nobody else | `test_a_notice_can_be_opened_again` |
| A6 | Rules 6, 7: each of the four reaches only the service manager, names who and which job, in the order of rule 7 | `test_each_flag_reaches_the_service_manager` |
| A7 | Rule 8: the same flag again replaces the one not yet seen | `test_the_same_flag_again_replaces_the_first` |
| A8 | Rules 9, 10: someone else's job, a done job, a bad kind and hostile words are refused, and a flag moves no job | `test_a_bad_flag_is_refused` |
| A9 | Rule 8: only the sender can take back an unseen flag within five minutes | `test_only_the_sender_can_withdraw_an_unseen_flag`, `test_seen_replaced_and_expired_flags_cannot_be_withdrawn` |
| M1 | Rules 1, 4, 5, 6, 11 on screen at 375 px as a technician and 1440 px as the service manager | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A8 pass. M1 at 375 px as Sana
Qureshi on the demo day at 10:30: the page opens with her day as a strip (1002 done, 1026 under
way, 1005 and 1035 to come, "1 of 4 jobs done", "Next: RO-1005 at 10:45 in Bay 1"). "Start job"
answers "RO-1026 is started." with "Undo"; Undo puts "Start job" back. Start, Done, then Undo
reads "RO-1026 is under way again." and the strip goes back to 1 of 4. "Running over" then "30
min", "Found more work" with a line, and "I need help" each answer "Sent to the service
manager"; a line that reads like an instruction is refused with the reason. Nothing scrolls
sideways. At 1440 px as the service manager the list reads "Needs help", "More work found",
"Running over", each with the technician and the job, above the parts to plan; "Seen" answers
"Marked." with "Undo", which brings the card back. "Reset day" asks "Clear today and start
again?" with "Yes, reset" and "Keep it".

The strip is drawn from the technician's own jobs, in the Technicians page's colours. It does
not yet mark when a part on its way is due on the bar itself; the line under it says so.

Not checked: the dark theme, a real phone, the live site, and "Cancelled" on the parts
counter's page, which has no Undo button yet (the request to open it again is accepted).

On the live site, 6 Dec 2026, after the push: at Lakeside, Asha started RO-2007 and took it
back, another technician starting it was refused (403), and Asha started it, finished it and
took the finish back, each answered with the day as it then stood. "I need help" from Pooja on
RO-1013 reached Main Street's service manager as "Pooja Rao · RO-1013"; the parts counter
sending one was refused (403). The strip showed on Pooja's page in the dark theme.

## Out of scope

A running-over flag does not move the technician's later jobs or warn their customers: the
service manager sees it and decides. Undo for an approved plan, a reported part or an ordered
part: those start other people's work at once. A history of flags on the job.
