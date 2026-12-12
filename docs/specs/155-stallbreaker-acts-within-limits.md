# 155 StallBreaker acts within limits

**Status:** Built · **Owner:** Anushka · **Depends on:** 109, 118, 127, 141, 145, 147, 154

## Why

The engine could plan a whole day in a second, but only once a person asked it to. A part that
would run short at 14:00 waited until someone noticed; a technician's "running over" changed
nothing on the board. With the day now running by itself (spec 154), StallBreaker watches it and
does what a good service desk would: it orders what it safely can, draws up plans before anyone
asks, keeps the board true when work runs over, and leaves every trade-off to a person.

## Rules

1. The service manager decides how much StallBreaker does on its own: nothing ("off"), draw up
   plans ("plan"), or also carry out what trades nothing off ("act"). A new day is "act". Only the
   service manager sets it.
2. Each time the shop catches up with its clock (spec 154 rule 4), StallBreaker does at most one
   thing, the most pressing, in this order (rules 3 to 6).
3. A job under way that its technician says is running over gets the extra minutes, and the work
   behind it is re-timed from now: fewest missed promises first, then fewest jobs moved. Its
   technicians are told what moved, and each customer now later than before is the service
   manager's to tell. This happens at "plan" and "act", once for each time it is said.
4. At "act", parts that a safe source can bring before their job starts, within the spending
   limit, are ordered ahead, as the parts counter's "Order ahead" does (spec 141). The plan does
   not change.
5. A part that needs a plan gets one drawn up, most pressing first: news from a source that the
   plan cannot absorb (spec 147), a part reported missing, a job past its start without its part,
   a job starting within 30 minutes without it, then any other. A shortage the parts counter is
   still checking, and one whose plans the service manager dismissed, are left alone. The plans
   say StallBreaker drew them up and when it saw the shortage. At "act", if the recommended plan
   trades nothing off (spec 109: no promise missed, no job moved, a safe source, within the
   spending limit, proven best, done by closing), StallBreaker carries it out; otherwise the plans
   wait for the service manager.
6. One decision at a time (spec 118 rule 1): while plans wait for the service manager and can
   still be approved (spec 154 rule 6), StallBreaker draws up no others. Plans that can no longer
   be approved are drawn up again. A thing it tried that came to nothing is not tried again until
   the plan changes.
7. What StallBreaker carries out on its own (rules 4 and 5) can be undone by the service manager
   for 5 shop minutes, while the orders it placed are still the live ones and not in yet. Undoing
   cancels those orders (a lending store gets its part back on the count), puts the job back as it
   stood, and removes what the action asked of people and its log lines. Nothing else in the day
   is touched. StallBreaker then leaves those parts to people for the rest of the day. Each
   undoable action is on the service manager's list with an Undo button until then. A plan that
   answers a source's news is always left to the service manager.
8. Whatever StallBreaker does is logged with StallBreaker as who did it, and the bell says so.
9. If StallBreaker fails while acting, what it was doing is dropped and logged as an error; the
   clock and the sources go on.

## Not in this spec

StallBreaker does not phone the local vendor: the parts counter's check stays a person's (spec
141). It does not send anything to customers. It never approves a plan that trades something off,
whatever the setting.

## Acceptance checks

`tests/test_agent.py`.

## Where it stands

Built.
