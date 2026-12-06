# 133 Parts stock

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 002, 113, 130 · **Code:** `backend/stock.py`, `frontend/src/StockPage.tsx`, `frontend/src/pages.css`

## Why

The parts counter can see what is on order and what the parts check flagged, but not the shelf
itself: how many of each part are here, how many today's jobs will use, what is short, and what
the sister stores hold. Whether a sister store can lend without running short is worked out for
every plan and shown nowhere outside a plan.

## Rules

1. Stock is the parts counter's third page, after Parts on order and Parts check.
2. It lists every part the shop keeps, one row each: on the shelf, needed by today's open jobs,
   left over, short, on order with the next arrival, and what each sister store holds. On a phone
   the table scrolls inside its card, and each row also says its numbers in one line under the
   part's name, so nothing has to be scrolled to.
3. A part is **Short** when a job still open today needs it, the shelf cannot cover it and nothing
   is ordered for that job. It is **On order** when nothing is short and at least one is on its
   way. Otherwise it is **Enough**. The page agrees with the parts check: the same jobs are short.
4. Short parts come first, then parts on order, then the rest by name.
5. For each sister store the row says how many it holds and whether lending one is safe, by the
   rule plans already use (107): the share of past months in which demand was above what the store
   would have left. A store with none to lend says so.
6. A row opens to show the jobs that need the part today: the order, when it starts, and whether
   its part is on the shelf, short, reported missing, on order or received. Beside them it says
   for each sister store whether lending one is safe, with the reason, and what the part costs.
7. Tabs filter by All, Short and On order, each with its count, and a search box filters by part
   name or number.
8. The page reads the day and changes nothing. Ordering stays on Parts check and in a plan.

## API

`GET /api/stock` gives `counted_min`, `now_min` and `parts`, one per part:

- `part_id`, `name`, `unit_cost`, `status` (`short`, `on_order` or `enough`)
- `on_hand` (the shelf as counted), `needed` (by jobs still open), `spare` (left after today's jobs)
- `short` (how many are missing), `on_order` (how many are on the way), `next_arrival_min`
- `stores`: `[{id, name, on_hand, can_lend, safe, risk, basis}]` for lending one
- `jobs`: `[{ro_id, qty, start_min, state, source_name, arrives_min}]`, soonest first

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 2, 4: all 15 parts, once each, short first then on order then by name | `test_every_part_is_listed_once_in_order` |
| A2 | Rule 3: on the demo day the short parts are the three the parts check flags, and the missing counts add up to its five shortfalls | `test_short_agrees_with_the_parts_check` |
| A2b | Rules 3, 6: a part a technician reports missing is short, and its job says "reported" | `test_a_reported_part_is_short_and_says_so` |
| A3 | Rules 2, 3: after ordering ahead, the parts ordered show as on order with their arrival, and the lending store holds fewer | `test_ordering_ahead_shows_on_order` |
| A4 | Rule 5: each sister store's line agrees with the lending rule for one part | `test_lending_follows_the_risk_rule` |
| A5 | Rule 6: a part's jobs are the open jobs that need it, and their quantities add up to `needed` | `test_a_parts_jobs_add_up` |
| A6 | Rule 8: asking for the page changes nothing | `test_stock_changes_nothing` |
| M1 | Rules 1, 2, 6, 7: the page at 1440 and 375 px, the tabs, the search and an opened row | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane, as Jaya Bose. A1 to A6 and A2b pass.
M1: at 1440 px the table shows 15 parts with the three short ones first; the tabs read All 15,
Short 3, On order 0 in the morning; searching "brk" leaves three rows; an opened row lists its
jobs and both sister stores. At 375 px the page does not scroll sideways and each row carries its
line ("2 here · 4 needed · 2 short"); from 761 px up that line is hidden, because the columns
say it. On the live site, after the plan for RO-1013 was approved, the tabs read Short 2 and On
order 1, and the gasket kit's row says 1 due 11:30. B1: `npm run build` passes.

## Out of scope

Counting or correcting stock, reorder points, ordering from this page, and parts the shop does not
keep.
