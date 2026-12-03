# 122 One rail for the three roles: who does what, and whose turn it is

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 116, 118, 119 · **Code:** `backend/roles.py`, `frontend/src/roles/`

## Why

The three roles share one day, but the screens do not show it. The role switch is three small
tabs in a corner. After a technician reports a missing part, nothing on the service manager's
tab says a decision is waiting, and the technician is not told where the report went. Each
screen opens on a box of instructions instead of the next thing to do. On every screen a person
should see which role they are, what that role should do now, what it can and cannot do, and
where the stalled job is between the three of them.

## Rules

**The rail**

1. Every role screen has a rail with the three roles, each with its icon and name: technician, service manager, parts counter. The current role is marked. On a phone the rail is a bar along the bottom of the screen.
2. Each role in the rail shows how many things wait on it. With nothing waiting there is no number.
3. Pointing at a role in the rail, or moving to it with the keyboard, shows what that role does, the first thing waiting on it, and a link to switch to it. A click or tap switches.
4. Next to the rail, the current role's panel lists what waits on it, most urgent first, each with the button that does it. Below the list, a closed section "What this role does" says what the role can do and what is not its job.

**What waits on whom** (worked out by the API, so every screen gives the same answer)

5. Technician: a part missing on their job that nobody has reported, that no safe source can deliver before the job starts, on a job that has started or starts within 30 minutes (the car is with them or about to be). It waits on the technician whose job it is. The rail counts the technician chosen on the technician screen (Pooja until someone picks another).
6. Service manager: the decision that is waiting (an open stall); a reported shortage whose decision was dismissed; a shortage like rule 5's on a job that starts more than 30 minutes from now, which the manager can plan ahead before anyone reports it.
7. Parts counter: an ordered part to chase (no answer by the time it should have one, or due and not here), first; then the parts that can be ordered ahead within the limit (one item for all of them); then each ordered part its source has not confirmed yet.
8. The manager's panel also lists, without counting them, the shortages waiting for a technician's report (rule 5), with a way to plan them straight away.

Spec 125 adds two things that wait: a changed plan for a technician to see, and a customer for the manager to tell.

**Whose turn it is**

9. A strip at the top of each role screen follows one stalled job through four steps: 1 Report (technician), 2 Decide (service manager), 3 Get the part (parts counter), 4 Back to work (technician). It names the job and the part, says in one sentence what happens next, and links to the role that owns the step when that is not the current role.
10. The job it follows: the open decision if there is one (step 2); otherwise the last decided stall whose part is not here yet (step 3); otherwise the first shortage waiting for a technician's report (step 1); otherwise the first shortage waiting on the manager (step 2); otherwise the last decided stall, its part here (step 4); otherwise none, and the strip says nothing is stalled.
11. The rail, the panel and the strip refresh with the screen (every 4 seconds), so a report made on one screen shows on the others.
12. Reading what waits changes nothing.

**The screens**

13. The "Start here" boxes go from all three screens: the rail, the panel and the strip replace them. This replaces 115 rule 9 and the guide parts of 116 and 118 rule 9.
14. On a wide screen: the rail, the panel, then the work. On a phone (under 760 px): the bar at the bottom, the panel first in the page, and a shorter strip.

## API

| Method | Path | Returns |
|---|---|---|
| GET | `/api/roles` | `{now_min, journey, todo: {technician, manager, parts}, later}` |

`journey` is `{step, owner, ro_id, part_id, part_name, says}`, with `step` 1 to 4 and `owner` a role, or `{step: null, says}`.
Each to-do item has `kind` (`report`, `decide`, `redecide`, `plan_ahead`, `chase`, `order_ahead`, `confirm`), `ro_id`,
`part_id`, `part_name`, `technician` and `text` (one sentence), and by kind `proposal_id`, `count` and `cost`,
or `source_name`, `arrives_min` and `chase`. `later` holds rule 8's shortages in the same shape.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 5 to 7, 10: on the fresh demo day at 10:30 the strip is at step 1 for RO-1013's gasket kit; Pooja and Meera each have a report; the manager has nothing waiting; the parts counter has one order-ahead item for 3 parts, $45 | `test_the_fresh_day_starts_with_the_technicians` |
| A2 | Rules 6, 10: after Pooja reports, the strip is at step 2, the manager has the decision, and RO-1013 is off Pooja's list | `test_a_report_hands_the_turn_to_the_manager` |
| A3 | Rules 7, 10: after a plan is approved, the strip is at step 3 and the parts counter has the new order to confirm | `test_an_approved_plan_hands_the_turn_to_the_parts_counter` |
| A4 | Rule 10: once the part is here, the strip moves to the next unreported stall, and to step 4 when none is left | `test_the_strip_moves_on_when_the_part_is_here` |
| A5 | Rule 7: a part to chase comes first on the parts counter's list | `test_a_part_to_chase_comes_first` |
| A6 | Rule 6: a reported shortage whose decision was dismissed waits on the manager | `test_a_dismissed_decision_stays_with_the_manager` |
| A7 | Rules 5, 6, 8: a shortage more than 30 minutes away waits on the manager; one waiting for a technician's report is listed for the manager but not counted | `test_the_30_minute_line_between_technician_and_manager` |
| A8 | Rule 12: reading what waits changes nothing | `test_reading_what_waits_changes_nothing` |
| A9 | Rules 1 to 4, 9, 11, 13, 14: in a browser, wide and phone, light and dark: the rail marks the role and its numbers; pointing at a role shows what it does; a report on the technician screen shows on the manager's rail within 4 seconds; no "Start here" box is left | manual check, below |

## Manual check (1 Dec 2026, local, Chrome)

- Wide (1366 × 820), dark: on the fresh day the strip is at step 1 for RO-1013 with "Your turn" on the
  technician screen; the rail shows 1 on the technician and 1 on the parts counter. Pointing at the
  parts counter shows its job, "3 parts can be ordered now…" and "Switch to parts counter".
- "Report it now" as Pooja: her number goes, the manager's rail shows 1, the strip moves to step 2 with
  "Go to the service manager". The manager's panel leads with "Do now · Decide"; RO-1007 is listed under
  "Not reported yet" and not counted. After approving, the parts counter's strip is at step 3 with
  "Your turn" and its panel lists the order ahead and the gasket kit to confirm.
- A report sent from outside the page showed on the manager's rail, panel and strip within 5 seconds.
- Hiding the panel gives the board the full width; showing it again restores it, and the choice is kept.
- Phone (375 × 812): the rail is a bar along the bottom with the numbers, the panel comes first, the strip
  fits, and the page does not scroll sideways. Light theme checked on the manager screen.
- No "Start here" box is left on any screen; no console or server errors.
- 2 Dec 2026: the fix for hiding the panel had broken the phone layout after the check above (the rule for
  mid-width screens outranked the phone rule, so the panel became a thin column). Fixed and checked again at
  375, 900 and 1366 px, panel shown and hidden.

## Out of scope

Real sign-in and permissions (still demo roles). Alerts outside the app. Lists per person for the
manager or the parts counter. Changing what each role may do (116 decided that).
