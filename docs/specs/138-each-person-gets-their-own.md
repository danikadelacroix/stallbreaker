# 138 Each person gets their own

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 116, 122, 124, 125, 130, 134 · **Code:** `backend/who.py`, `backend/app.py`, `backend/roles.py`, `frontend/src/api.ts`, `frontend/src/session.ts`, `frontend/src/roles/Shell.tsx`

## Why

Signing in chose whose pages the browser showed, and nothing more. The server answered every
request the same way: any browser could approve a plan, move the clock or reset the day, and a
technician's phone was sent every job, every customer and every draft message in the shop. A
technician also saw another technician's stalled job at the top of their own page. What a person
may see and do has to be decided where the data is kept.

## Rules

**Who is asking**

1. Every request says who is asking: the role, and for a technician which one. A request that does
   not say, or names a role that does not exist, is refused (401). So is a technician who is not on
   the day.
2. Two things need no one to be signed in: the health check, and the names on the sign-in page
   (the shop, its staff and its technicians).
3. The identity is claimed, not proven. There are no passwords or accounts; this is the place a
   real sign-in would plug in. The rules below hold for whoever the request says it is.

**Who may do what**

4. A request from a role that may not make it is refused (403) and changes nothing.

| | Service manager | Technician | Parts counter |
|---|---|---|---|
| Read the day | all of it | their own jobs | all of it |
| Read what waits on people | everyone's | their own | their own |
| Read their bell | their own | their own | their own |
| Read a note, report a part missing | yes | yes | yes |
| Say a part is here | yes | on their own job | yes |
| Record that a source confirmed | yes | no | yes |
| Mark a notice | "Told" for a customer | "Got it" on their own | no |
| Parts check, stock, a drafted plan | yes | no | yes |
| A source's new time, re-plan a late part, order ahead | yes | no | yes |
| Draft a plan for a missing part | yes | no | no |
| Approve or dismiss a plan, read its words | yes | no | no |
| Today, customers, technicians, the log | yes | no | no |
| Move the demo clock, reset the day | yes | no | no |

5. A technician may report a part missing on any job, as before (124 rule 6): they are on the
   floor and see it. The log says who reported it.

**What a technician is sent**

6. A technician's day holds their own repair orders only, with the bays, the shop's people and the
   clock. No other job, no other customer, no drafted plan.
7. What waits on people holds only what waits on that technician. The stalled-job tracker is about
   one of their own jobs or is empty, and it speaks to them ("Your job RO-1013 ...").
8. A note from a technician's screen is read as theirs, whatever the request says about who wrote
   it.
9. The parts counter is sent its own list and the tracker, and no message drafted for a customer.

**The log names people**

10. The log records who did it, by name: who approved a plan, who reported a part missing, who
    said a part was here or that a source confirmed, who accepted a late part's new time and who
    ordered parts ahead. The Activity page shows the name on a decision and on a report.

**On the screens**

11. The sign-in page reads the names from the open list (rule 2).
12. A technician's page shows the tracker once their stalled job is past the report: while it
    still waits for their report, the "Report it" card says so and the tracker stays away.
13. The person menu offers the technician last signed in on this browser, so a visitor who looks
    at another role can come back to the same person. Signing out forgets them.
14. Switching person or signing out drops what the last person's pages held, so nothing of theirs
    is painted for the next.
15. A session the server no longer accepts (rule 1) goes back to the sign-in page.

## API

Requests carry `X-Role: manager|technician|parts`, and for a technician `X-Person: <technician id>`.
`GET /api/people` gives `{store, staff, technicians}` and needs neither. `GET /api/feed` no longer
needs its `role` and `technician` parameters; when they are sent they must name the caller (403
otherwise), and a technician not on the day is answered 401 like everywhere else, not 404. Log entries gain `by`, the person's name; a decision keeps `decided_by`, the role.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 2: no role, an unknown role and a technician not on the day are refused; health and the sign-in names are open | `test_nobody_gets_in_without_saying_who_they_are` |
| A2 | Rule 4: a technician cannot draft, approve or dismiss a plan, move the clock, reset, or read the log, today, customers, technicians, stock or the parts check, and the day is unchanged | `test_a_technician_cannot_do_the_managers_work` |
| A3 | Rule 4: the parts counter cannot approve, move the clock, reset or read the log and customers, and can still order ahead | `test_the_parts_counter_cannot_decide` |
| A4 | Rule 6: Pooja's day has her jobs only, and no other customer's name anywhere in it | `test_a_technician_is_sent_only_their_own_jobs` |
| A5 | Rule 7: with RO-1013 stalled, Pooja's tracker speaks to her and Meera's is empty; each is sent only her own to-dos | `test_a_technician_is_told_only_about_their_own_stall` |
| A6 | Rule 4: a notice is marked only by the person it is for | `test_a_notice_is_marked_by_the_person_it_is_for` |
| A7 | Rule 4: a technician says "it is here" for their own job only, and cannot record a source's confirmation | `test_a_technician_says_it_is_here_only_for_their_own_job` |
| A8 | Rule 4: a person reads only their own bell | `test_a_person_reads_only_their_own_bell` |
| A9 | Rule 8: a note from Pooja's screen sent as Meera's is read as Pooja's | `test_a_technician_speaks_only_as_themselves` |
| A10 | Rule 9: the parts counter is sent no customer message | `test_the_parts_counter_is_sent_no_customer_messages` |
| A11 | Rules 5, 10: the log names who reported, who approved and who said the part was here | `test_the_log_names_who_did_it` |
| M1 | Rules 11 to 15 in the browser, as the three people, at 1440 and 375 px | manual |
| M2 | Signed in as a technician, approving and resetting from the browser's console is refused | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A11 pass. M1, at 1440 px: the
sign-in page lists the people from the open list. As Pooja, the page shows the "Report it" card
and no tracker; after her report the tracker reads "Your job RO-1013 is short of the water pump
gasket kit", and after the plan "Local vendor has the order for the water pump gasket kit for
your job RO-1013, due 11:30". Meera is sent her own four jobs and nothing about RO-1013; Diya is
sent her changed job and "None of your jobs is stalled". The Activity page reads "Plan approved
by Leela Nair" and "reported missing by Pooja Rao". After signing in as Diya and then as the
service manager, the person menu offers Diya Mehta and Jaya Bose. The parts counter's three
pages load with every request answered. A session for a technician who is not on the day lands
on the sign-in page with nothing kept. At 375 px Pooja's page shows her changed plan, the
tracker and her job. M2: signed in as Pooja, resetting, moving the clock, drafting a plan and
reading the log, customers and stock from the console were each refused with "Only the service
manager can do that" (or "the service manager or the parts counter"). Not checked: the dark
theme (no styles changed), a real phone, and the live site. B1: `npm run build` passes.

On the live site, 6 Dec 2026, after the push: signed in as Pooja, `/api/day` held her two jobs
and no other technician's, and reset, the clock, a new repair order, the log, Customers and the
job types were each refused (403) when asked for from the browser's console as her.

## Out of scope

Passwords, accounts and tokens (rule 3). Hiding one technician's name from another. Limits within
a role, such as a second manager who may only read.
