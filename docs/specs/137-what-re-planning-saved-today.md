# 137 What re-planning saved today

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 004, 113, 130, 132 · **Code:** `backend/impact.py`, `backend/stalls.py`, `frontend/src/Impact.tsx`, `frontend/src/LogPanel.tsx`

## Why

Each plan card compares the plan with waiting for the part. Once the plan is approved the
comparison is gone: the log keeps what was decided, not what it was decided against. Nobody can
say at the end of the day what the re-plans were worth, in promises, in lateness and in parts.

## Rules

1. When a plan is approved, the log keeps the comparison that was on its card: the late minutes
   of the approved plan beside its missed promises, and what waiting for the part with nothing
   else changed would have meant: the source waited for, when its part would arrive, what it
   costs, and the promises missed and late minutes.
2. For one plan, **promises kept** is the promises waiting would miss less the promises the plan
   misses. **Late minutes avoided** is counted the same way. **Extra spend** is the plan's part
   less the part of the source waited for; a plan that keeps the source already ordered from
   spends nothing more.
3. Today's figures are the sums over every plan approved today. A plan approved before this spec
   has no comparison in the log: it counts as a plan, and is left out of the sums.
4. Today (132) shows the figures in a band under its four numbers once a plan has been approved:
   promises kept, late minutes avoided, and what the plans' parts cost with how much of that is
   extra. Before the first plan the band is not shown.
5. Activity shows the same band above the log. Each approved plan's line in the log also says
   what it was compared with and what it saved.
6. The figures compare two plans as they stood at the moment of approval. They say what the
   approved plans expect against waiting, not what happened afterwards.
7. A figure can go the other way: a manager may approve a plan that keeps a promise at the price
   of more late minutes in all. The band then says "more late minutes", not a saving.
8. Parts ordered ahead by the parts check (113) are not a plan and are not in these figures.
9. Reading the figures changes nothing.

## API

`GET /api/today` gains `replanning`:

- `plans` (approved today) and `measured` (those with a comparison in the log)
- `promises_kept`, `late_minutes_avoided`, `parts_spend`, `extra_spend`, summed over the measured
- `each`: `[{log_id, at_min, ro_id, part, source, cost, extra_cost, promises_kept,
  late_minutes_avoided, waited_for, waited_until_min}]`, oldest first

`GET /api/log` entries for an approved plan gain `late_minutes` and `if_nobody_replans`
`{source, arrives_min, cost, missed_promises, late_minutes}`. A proposal's `no_replan` gains `cost`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 4: in the morning there are no plans and every figure is 0 | `test_nothing_to_show_in_the_morning` |
| A2 | Rules 1, 2: after the recommended plan for RO-1013 at 10:30, one plan: 1 promise kept, 345 late minutes avoided, $85 on parts; the figures are the card's own, and the log entry carries the comparison | `test_one_plan` |
| A3 | Rule 3: a second approved plan adds its own figures to the first | `test_two_plans_add_up` |
| A4 | Rule 3: a log entry with no comparison counts as a plan and not in the sums | `test_an_older_plan_is_not_measured` |
| A5 | Rule 8: ordering ahead adds no plan and no spend here | `test_ordering_ahead_is_not_a_plan` |
| A6 | Rule 9: asking for the figures changes nothing | `test_impact_changes_nothing` |
| M1 | Rules 4, 5, 7: the band on Today and on Activity before and after a plan, at 1440 and 375 px, and the line in the log | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A6 pass. M1: in the morning
neither Today nor Activity shows the band. After the plan for RO-1013 was approved (Local vendor
at 11:30 for $85, against waiting for the OEM depot until 14:30) both show "Re-planning today,
1 plan approved, against waiting for the part" with 1 promise kept, 345 late minutes avoided and
$85 spent on parts, "$85 more than waiting". The plan's entry in the log reads "Against waiting
for OEM depot (14:30): 1 promise kept, 345 late minutes avoided." At 1440 and 1280 px the band is
one row under the four numbers; at 375 px its heading sits above the three figures. Seen in both
themes. B1: `npm run build` passes.

## Out of scope

Money for labour or for a customer's goodwill, figures over more than one day, and checking the
forecast against what really happened.
