# 148 Less on the page

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 119, 130, 132, 137, 145, 147 · **Code:** `frontend/src/StallCard.tsx`, `frontend/src/roles/Shell.tsx`, `frontend/src/roles/TechnicianView.tsx`, `frontend/src/DayStrip.tsx`, `frontend/src/Inbox.tsx`, `frontend/src/IntakePanel.tsx`, `frontend/src/TodayPage.tsx`, `backend/today.py`

## Why

The same four people who used the app for a day (147) counted what was on each page. With a
decision open, the service manager's Schedule showed about 555 words and 16 blocks of text
before "Approve this plan", and said the comparison with doing nothing three times. A
technician who reported one part read "sent" four times on a phone. Several lines explained the
page to its reader and told them nothing about the job.

This spec changes what earlier specs put on the screen: the tracker's sentence (130 rule 17),
the facts under the plan's numbers (119 rule 6) and the band on Today (137 rule 4).

## Rules

1. The tracker for a job short of a part is one row: what state it is in, the job and the part,
   the four steps, and "Your turn" when it is. The sentence under the steps is no longer shown.
   It stays as the row's tooltip and for screen readers.
2. The recommended plan shows, in this order: the source with its time and cost, one reason,
   four numbers, what it needs from the service manager, and the two buttons. What moves, what
   happens if the part is late or the source falls through, the bay, and the customer's draft
   sit behind one fold under the buttons. The comparison with not re-planning is said once on
   the card, in the reason, and once with the sources. Another plan is its numbers on one line,
   what it needs, the buttons and the same fold.
3. The list of what waits on a person has no labels that explain its counter, and says "One
   decision at a time" in place of a sentence about stalls.
4. On the technician's page the list is not shown when nothing waits. A part the technician
   reported is said once, where the report was made, and on the job itself. Photos and the four
   flags are on the job in hand or under way; a later job keeps its parts and their buttons.
   Under the day strip only a part on its way is named. The sentence about provisional times is
   gone: the job's badge already says it is waiting.
5. Today no longer carries the band that scores re-planning; it stays on Activity. A part that
   is being planned is "missing", whether or not anybody reported it, so Today does not say
   "reported" where the list beside it says nobody has.
6. The note box says in one line that notes are read by AI and what is removed first. That
   speech runs in the browser is the Speak button's tooltip. A problem with the microphone is
   still said in words.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 5: Today's lines still name an owner and tell the truth about the shelf | `tests/test_today.py`, `tests/test_trust.py` |
| M1 | Rules 1, 2, 3 on the service manager's Schedule with a decision open | manual |
| M2 | Rules 1, 4, 6 as a technician at 375 px, before and after a report | manual |
| M3 | Rules 1, 6 as the parts counter | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 7 Dec 2026, locally in the app's browser pane, Main Street at 10:30.

- M1: with the plans for RO-1013 open, the decision read 237 words where it had about 555, and
  "Approve this plan" was on the first screen of an 800 by 768 window. The fold under it read
  "What moves, what if it is late, what the customer is told".
- M2: Pooja's page was 1222 px tall at 375 px wide. After "Report it now" the word "sent"
  appeared once, the list above the day strip was gone, and the job's badge read "Waiting for
  a decision".
- M3: the parts counter's page opened with the one-row tracker, the note box and the table.

Not done, from the same count: the "If it falls through" column of the ordered parts table;
Activity as one line per event; the sentence about past months on every Stock row; Parts check
folded into Parts on order; one set of names for a job's four states across Schedule,
Technicians, Repair orders and Customers.
