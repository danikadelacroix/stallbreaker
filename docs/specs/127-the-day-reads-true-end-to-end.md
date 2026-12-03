# 127 The day reads true from start to end

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 103, 113, 116, 122, 125, 126 · **Code:** `backend/roles.py`, `backend/stalls.py`, `backend/notices.py`, `backend/words.py`, `frontend/src/roles/`, `frontend/src/OrderPanel.tsx`

## Why

On 3 December the whole day was walked as each role, on a phone-sized screen, against the real API
and the real note reader: Pooja reports RO-1013's gasket kit, the manager approves the local vendor,
the vendor cannot supply, the manager approves Sister store East, the parts counter records the
confirmation from a typed note, the clock passes 12:20 with no part, and the part comes in at 12:30.

Every step worked, but six screens said something untrue or confusing on the way:

- A report that had just come in reached the manager as "its plans were dismissed".
- After Pooja reported, the "whose turn" strip jumped to Meera's unreported job and told Pooja
  "Your turn". After the part came in it again told Pooja it was her turn on Meera's job.
- "Local vendor cannot supply" reached the manager as "its water pump gasket kit is late".
- After sending "cannot supply", the parts screen said "Sent to the service manager", then "the
  service manager is still deciding RO-1013", then "Decide the open stall first", which is not the
  parts counter's to do.
- The part came in late, the job moved from 12:20 to 12:30, and Pooja's notice and the customer's
  message still said 12:20 and 15:20.
- A message drafted by the model had a long dash in it.

## Rules

**The service manager**

1. A report with no plans yet is the manager's to plan: "RO-1013's water pump gasket kit was
   reported missing. It needs a plan." Only a report whose plans were closed without a decision is
   called dismissed.
2. When a source's news needs a new plan, the manager's item says what the source said: it cannot
   supply, it has not answered, or its new time.

**Whose turn it is**

3. The strip follows one stall at a time, in this order: a decision that is open; a report waiting
   for its first plan; a part on its way for the latest plan; a stall still to report; a report whose
   plans were closed, or a shortage the manager can plan ahead; the latest job back at work. Once a
   part is here the strip moves on to the next stall, as spec 122 says.
4. A part on its way that is past its arrival time says so: "was due 12:20 and is not here yet".
5. On the technician's screen, "Your turn" shows only to the technician whose job it is. Anyone else
   is told whose it is.

**The parts counter**

6. A part whose news is with the service manager says so and offers nothing else to press.
7. While another stall is being decided, the parts counter can still record that a source confirmed
   a part or that it is here, and can still report a part missing. Only news that needs a new plan
   waits, and the screen says it waits for the manager, not that the parts counter should decide.

**When a part comes in late**

8. If a part comes in after its job was due to start and the job moves, each technician whose job
   moves gets a notice with the new time, replacing one they have not seen yet. A customer whose car
   will now be ready later than promised, and later than before, is the manager's to tell again.

**Words to customers**

9. A model's customer message has no long dashes. They become commas.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1: a fresh report is "needs a plan", a dismissed one is "dismissed" | `test_a_fresh_report_needs_a_plan_and_a_dismissed_one_says_so` |
| A2 | Rules 3, 5: after a report the strip is on that stall at step 2, and names whose job a report is | `test_the_strip_stays_on_the_reported_stall` |
| A3 | Rule 2: cannot supply, no answer and a new time each read as what the source said | `test_the_manager_reads_what_the_source_said` |
| A4 | Rules 4, 8: a late part shows as overdue; when it comes in, the technician and the customer are told the new time | `test_a_late_part_retimes_and_tells_who_it_moves` |
| A5 | Rule 9 | `test_a_model_message_has_no_long_dashes` |
| A6 | Rules 5 to 7 in a browser, phone width | manual check |

## Manual check (3 Dec 2026, local, Chrome at 375 px, with `openai/gpt-oss-120b`)

- Technician, as Pooja: "Your turn" on RO-1013. As Diya on the same step: "It is Pooja's to do, not
  yours." After Pooja reports, the strip stays on RO-1013 at "Decide".
- Service manager: "Reported missing · RO-1013's water pump gasket kit was reported missing. It needs
  a plan." After the parts counter's "Cannot supply": "Local vendor cannot supply its water pump gasket
  kit."
- Parts counter, after "Cannot supply": the gasket kit reads "With the service manager for a new plan"
  with no buttons, the panel says the part is with the service manager, and "Decide the open stall
  first" is gone. "Report missing" still works on the other parts.

## Out of scope

The parts counter being told to cancel the old request with a source that was replaced (it is in
the decision log as "To do by hand"). Who reported a part and when: reports do not record it yet.
