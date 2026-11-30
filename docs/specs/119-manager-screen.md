# 119 The service manager's screen

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 004, 005, 107, 108, 113, 116, 118 · **Changes:** 006 (layout of the manager's view) · **Code:** `frontend/src/App.tsx`, `frontend/src/Inbox.tsx`, `frontend/src/StallCard.tsx`

## Why

The manager's view grew one panel at a time: seven number tiles, a chase strip, a note box, a parts
check table, a stall card with an eight-column table, the board, a job panel and a log, all stacked. A
manager opening it cannot tell what needs them, and the one decision that matters is buried in text.
Nothing about what the engine does changes here; this is about what the manager sees first.

## Rules

**What needs you**

1. One list, "Needs you", holds the current draft, every saved shortage, other jobs the parts check found short that need a plan, orders to chase, and parts that can be ordered ahead. The manager can open a draft from any saved shortage. Switching to another shortage closes the current draft and keeps both reports.
2. Picking an item leads to its action. A saved shortage asks for plans, a part to chase opens that job, and ordering ahead is one button. Shortfalls found only by the parts check can be opened once the current draft closes.
3. When nothing needs the manager, the list says so in one line.
4. The day's counts are one line, with promises missed as the one number that stands out.

**The decision**

5. A stall's decision leads with the recommended plan: where the part comes from, when it arrives and what it costs; then promises missed and late minutes, each next to what happens if nobody re-plans; then jobs moved and time the bay is blocked. One sentence says why it needs the manager (111), and one button approves it.
6. What moves, how late the part can be (108), the way back if the source falls through (113), the bay decision (109) and any times that are still provisional stay on the card, below the numbers.
7. A second plan, when the engine offers one, is shown smaller, with the same numbers and its own preview and approve buttons.
8. The source comparison (107) is one step away: closed at first, open when the manager has chosen a source. Everything it could do before, it still does.

**The rest of the day**

9. The board is always on the page and previews the plan being looked at.
10. A job's details open in a panel at the side when a job is picked, and close again. They do not hold a column open when nothing is picked.
11. The note box is one step away, since technicians and the parts counter have their own (116).
12. The log is at the bottom, as before.
13. On a phone the order is: what needs you, the decision, the board. Nothing scrolls sideways except the board and tables inside their own cards.

## Acceptance checks

| # | Check | How |
|---|---|---|
| M1 | Rules 1 to 3: on a fresh day the list shows the shortfalls and the order-ahead item; after a technician's report the stall is first; with everything decided it says nothing needs you | manual, browser |
| M2 | Rules 1 and 2: switch drafts between two reported shortages and close the draft. Both reports stay in the queue. A shortfall found only by the parts check waits until the draft closes | manual, browser |
| M3 | Rules 5 to 8: RO-1013's decision shows Local vendor first with 1 against 2 promises and 30 against 375 late minutes; the comparison opens; "Use this one" on another source still re-plans; approve works | manual |
| M4 | Rules 9, 10: picking a job on the board opens its details at the side; closing returns the board | manual |
| M5 | Rule 13 and both themes: no sideways page scroll at 375 px | manual |
| A1 | The three-role handoff still passes (118 A6), and every screen type-checks in CI | existing tests |

## Where it stands

Checked on 29 Nov 2026 in Chrome with a scripted run. On a fresh day the list held RO-1013, RO-1007 and
"3 parts can be ordered now" (M1). RO-1013's decision led with Local vendor, 1 promise against 2 and 30
late minutes against 375 if nobody re-plans, with a second plan shown smaller; the comparison was closed
at first, and "Use this one" on Sister store East re-planned with the comparison left open (M3). With the
stall open, RO-1007 could not be opened and the list said why (M2). Approving emptied the stall from the
list; picking RO-1013 on the board opened its details at the side and Escape closed them (M4). No sideways
scroll at 375 px in either theme (M5). The role handoff, audit and demo-day browser checks still pass.
A plan for a source the manager chose is labelled as theirs, not as recommended.

## Out of scope

Deciding several stalls at once. Any change to what the engine computes or the API returns.
