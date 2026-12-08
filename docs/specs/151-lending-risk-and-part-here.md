# 151 Lending risk over the restock day, and "your part is here"

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 004, 107, 125, 127, 133, 141, 146, 147 · **Code:** `backend/risk.py`, `backend/sourcing.py`, `backend/notices.py`, `backend/stalls.py`, `backend/roles.py`, `frontend/src/StallCard.tsx`, `frontend/src/Board.tsx`, `frontend/src/roles/`

## Why

The old lending rule asked: in how many past months did the lending store sell more than it
would have left? For a store lending its last unit that is every month with any sale, so
Sister store North read as 71% risky and was never recommended, although it was the quickest
and cheapest source. That measure is wrong for the question. The lender is not short for a
month. Its replacement is ordered the same day and is back the next working day. The risk
worth showing is the chance it needs the part in that one day.

Two smaller gaps came out of the same walk through the day. When a part came in before its
job's time, the technician was told nothing, and the row of steps said "Back on track" while
the job could not start yet. And two plans that use the same source read like one plan twice.

## Rules

**Lending risk**

1. The risk of lending is the lending store's own risk, and it covers the restock window: one
   working day. For each of the part's 51 real months, the units sold are spread evenly over
   26 working days, which gives the chance that more than what the store would have left are
   asked for on one day. The risk is the average of that chance over the months.
2. A store above 10% is marked "Risky to lend" and is not chosen unless the service manager
   forces it. A part with no sales history cannot be judged and is marked risky.
3. `risk_basis` says it in words: what the store would have left, until when, and how many it
   sells a month.
4. The rule counts on the replacement being ordered. So every time a sister store lends a part
   (an approved plan, or parts ordered ahead), the parts counter gets "Replace the lent part",
   with "Ordered" to tick. It can be taken back like any other tick. The activity entry shows
   whether it has been ordered.

**The technician and a part that is in**

5. When a part a job was stalled for is marked received and the job keeps its time, the job's
   technician gets "Your part is here" with when and where the job starts, and "Got it". If the
   job's start is still ahead it says the service manager may move it up. A "Your plan changed"
   the technician had not seen yet for that job is replaced by it: one card, not two. A part
   ordered ahead of a job that never stalled raises no card.
6. The row of steps says "Back on track" only once the job can go on. While its start is still
   ahead it says "Part is here" and the start time.
7. If the service manager then moves the job up, the technician's card becomes "Your plan
   changed" with the new time.

**The plan card**

8. When another plan uses the same source and arrival as the recommended one, its card says
   so and lists only what differs.
9. Above the board, the preview line has a switch between the plans on offer.
10. In the sources table the risk column is headed "Risk to the lender" and shows the number;
    the reason is on hover. Outside suppliers show "none". Their stock column says "orders it
    in".

## What changes in the demo day

Sister store North is now the recommended source for RO-1013's gasket kit: here at 11:10 for
$15, with 10 late minutes, against 11:30, $85 and 30 late minutes from the local vendor. No
store in the seeded day is above the limit.

## Acceptance checks

`tests/test_lending.py`: the rule on a made-up series, North recommended and safe, the
replacement task and its tick, the technician's card and what replaces it, the row of steps.

## Where it stands

Checked locally in the browser on 8 Dec 2026 as all three roles. Checked on the live site the
same day through its API: North recommended at 11:10 for $15, the replacement task, "Your part
is here", and the move up to 10:30. The live screens themselves were not clicked through.
