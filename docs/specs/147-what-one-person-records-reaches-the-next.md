# 147 What one person records reaches the next, and the screens agree

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 118, 121, 125, 127, 132, 135, 141, 145 · **Code:** `backend/stalls.py`, `backend/claims.py`, `backend/roles.py`, `backend/today.py`, `backend/customers.py`, `backend/feed.py`, `backend/app.py`, `frontend/src/StallCard.tsx`, `frontend/src/Inbox.tsx`, `frontend/src/roles/PartsView.tsx`

## Why

Four people used the app for a full day, each in one role, and wrote down what went wrong. The
worst of it was not a crash. It was the app losing something a person had told it, or two
screens saying different things about the same job.

The parts counter recorded that a part would come at 13:10, not 11:10. Plans were drawn up for
the service manager. Then another part was received, the day changed, the plans were thrown
away as out of date, and the 13:10 went with them. The job still showed 11:10 and nobody had
anything to do.

A source said it could not supply a part. The parts counter's list still offered "They
confirmed" for the same order. One press of it closed the service manager's open decision and
marked the part as coming.

On the untouched morning the bell said "every promise met", Today said five promises were at
risk, and Customers said the same five cars were on time. Today said "No belt tensioner on the
shelf" while Stock showed two. Rows at risk named no owner.

## Rules

**What a source said is kept**

1. When a source gives a new time the plan cannot absorb, says it cannot supply, or does not
   answer, that is kept with the order, apart from the plans drawn up for it. It stays until the
   service manager approves a plan for the part, the part is received, or a new time that the
   plan holds is recorded. While it is kept and no plans for it are open, the service manager's
   list opens with "Needs a new plan" for that job, with what the source said, and "See the
   plans" draws the plans up again from the present moment. A time that has already passed is
   planned as a part with no time. The parts counter sees the time it recorded under the old
   one, marked as with the service manager.
2. While a new time or a refusal is with the service manager, "They confirmed" is refused for
   that order (409, saying what the source said and who has it) and is not offered. The parts
   counter can still say the part is here, which is always true to say, or take another step
   from "More". "No answer" does not block a later "They confirmed": that is the answer.

**The board and the plan card**

3. A job waiting for a part is drawn in the accent colour on every bar, never the green of work
   in progress, and the board's key names it.
4. The plan card no longer marks every finished plan "Proven best". A plan the solver could not
   finish in time is still marked. When a source the shop holds risky would get the customer a
   better day than the recommended one, the recommended card says so in one line. In the table
   of sources the rows read "Recommended" and "Risky to lend", and the column for how late the
   part may be is left out when every row reads the same.

**The screens say the same thing**

5. A job planned on time but short of a part is "at risk" everywhere: the Schedule strip counts
   it beside the missed promises, Today lists it, and Customers says "At risk" for its car, not
   "On time". The morning line in the bell says each job is planned to finish by its promise,
   not that every promise is met. Today's reason says the truth about the shelf: when earlier
   jobs take what is there, it says so and does not say there is none. Every row at risk says
   whose move it is: the parts counter's to order, the technician's to report, or the service
   manager's to plan. A job is called stalled only once it has stopped for the part; before
   that it is short of a part.

**The log and the technician**

6. A plan the service manager draws up before anybody has reported the part says so: "Nobody
   has reported it yet: you are planning ahead." A part that was reported is said to have been
   reported at the time it was, not at the time the plans were drawn up. "Running over" is for
   a job under way: it is refused for a job nobody has started (409) and is not offered on one.

**When something goes wrong**

7. When the day changed under a person, or could not be saved or loaded, or the shop did not
   answer at all, the message says that in plain words and what to do next, with no browser or
   storage wording. The question before a reset stays until it is answered. An address the app
   does not have opens the app, not a bare error page.

## API

A new table `source_said` (`ro_id`, `part_id`, `request_id`, `why`, `arrives_min`, `at_min`)
holds rule 1's news; `why` is `new_time`, `cannot_supply` or `no_answer`. Each part's `request`
in `GET /api/day` gains `said` (`{why, arrives_min, at_min}` or null). `GET /api/roles` gains
items of kind `late_part` in the service manager's list (with `why`, `arrives_min` and the
`request` to plan for) and `with_manager` in the parts counter's. `GET /api/today` gives each
row under `watch` a `whose` line. `GET /api/customers` gives each row `short_of_part`. A
proposal carries `reported_min`, null when nobody reported the part. `POST /api/requests/answer`
with `confirmed` and `POST /api/notes/flag` with `over` answer 409 as rules 2 and 6 say.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1: a new time is still on the service manager's list and on the order after another receipt overtakes its plans, and goes once a plan is approved | `test_a_late_time_outlives_its_plans` |
| A2 | Rule 2: after "cannot supply", "They confirmed" is refused and the decision stays open; "It is here" still works | `test_a_refusal_is_not_wiped_by_a_stale_button` |
| A3 | Rule 5: on the untouched day every row at risk has an owner, Today does not say the shelf is empty when it is not, the morning line does not say every promise is met, and Customers marks the same cars | `test_the_opening_screens_agree` |
| A4 | Rule 6: a plan made ahead is not called a report, and a report keeps its own time | `test_a_plan_made_ahead_is_not_called_a_report` |
| A5 | Rule 6: "Running over" is refused until the job is started | `test_only_a_started_job_runs_over` |
| M1 | Rules 1, 2 on screen as the parts counter and the service manager | manual |
| M2 | Rules 3, 4, 5, 7 on screen | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 7 Dec 2026, locally in the app's browser pane, Main Street at 10:30. A1 to A5 pass.

- Rules 1, 2 (M1): with the parts ordered ahead, the parts counter recorded 13:10 for RO-1017's
  belt tensioner from Sister store North, due 11:10. The gasket kit for RO-1013 was then
  received, which closed the open plans. The parts counter's list kept RO-1017 as "With the
  service manager" with only "It is here after all" and "More"; the table read "11:10, now
  13:10 · Late". "They confirmed" answered 409. The service manager's list opened with "Needs a
  new plan · RO-1017: Sister store North now says 13:10 for its belt tensioner", and "See the
  plans" opened the decision for 13:10.
- Rule 3: the board's key shows "Waiting for a part" in its own colour.
- Rule 4: the plan card shows "Recommended" and no "Proven best".
- Rule 5: on the untouched day the Schedule strip read "0 promises missed · 5 at risk". Today
  listed the same five with lines such as "Earlier jobs take the belt tensioner on the shelf,
  and none is ordered for this one. Meera has it to report. You can plan it now." Customers
  read "At risk: planned ready by 13:30 for a promise of 14:00, but a part it needs is not here
  yet." for RO-1013. The tracker for the same job was headed "Short of a part".
- Rule 6: Pooja's page offers "I need help", "Found more work" and "Need the customer's OK" on
  a job she has not started, and no "Running over".

On the live site after the push on 7 Dec 2026, on a day of its own at 10:30: `/no-such-page`
opened the app, and a missing file under `/assets/` still answered 404. With the parts ordered
ahead, 13:15 was recorded for RO-1017's belt tensioner and the gasket kit for RO-1013 was then
received. The service manager's list opened with "Needs a new plan · RO-1017: Sister store
North now says 13:15 for its belt tensioner", "See the plans" opened the decision, "They
confirmed" answered 409, and the parts counter's list said the order was with the service
manager.

Not done, from the same day of use: the screens do not refresh by themselves when the clock
moves; a job's taps (Start, Done) and its plan can still disagree; a technician cannot start a
job early when its part comes in early unless the service manager moves it up; money totals on
two screens are counted differently; and only one decision can be open at a time, so a second
late part waits on the list until the first is decided.
