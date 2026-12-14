# 154 The day runs by itself

**Status:** Built · **Owner:** Anushka · **Depends on:** 117, 123, 141, 147, 152

## Why

Until now nothing in the shop moved unless a person moved it. The service manager dragged the
clock, and the parts counter typed in every answer from every source: confirmed, here, later, no.
A real service day does not wait for anyone. Time passes, suppliers answer, parts turn up. This
spec makes the day run on its own, so that what the shop does about it (spec 155) can happen
without a person starting it.

## Rules

1. The shop's clock can run by itself. A running clock is kept as the shop time it ran from, the
   real time it ran from, and its speed. The shop time is where it ran from plus the real time
   since, times the speed, in whole minutes. It never passes 18:00, and stops there.
2. A new or reset day runs at real time from 10:30, counted from the first time anyone looks at it.
3. The service manager can hold the clock, let it run again, and pick its speed: real time, 10
   times or 30 times as fast. Any other speed is refused. Setting the clock by hand while it runs
   carries on from the new time. Only the service manager does any of this.
4. Nothing runs in the background, and time passing alone is never saved. The shop's time is
   worked out from the clock the day was saved with, on every request and by whichever server
   copy answers, so all of them show the same time. Each screen, as it refreshes, also asks the
   shop to catch up (`POST /api/clock/tick`): that applies what the sources were due to do and
   lets StallBreaker act (spec 155), and only those are saved. Time does not run past something a
   source is due to do until a tick has applied it. The clock stopping at 18:00 is saved.
5. Time passing does not make a screen out of date. A change is refused as made on an old screen
   only when a person changed the day after that screen last looked. What the clock and the sources
   did meanwhile is checked where it matters, as before (a request's revision, a plan's version).
6. A plan that is waiting for approval is not voided by time passing, nor by a source confirming
   an order (that leaves the schedule as it was). Approved after the clock has moved on, it is
   worked out again from the current time with the source it chose, so the order is placed when
   it is approved and the part arrives when it really can. It is carried out if it still keeps as
   many promises at no more cost; otherwise approving it is refused: the day moved on, see the
   plans again. Its log line and notices carry the time it was approved.
7. Sources act on their own as the clock passes. Each request is confirmed by its source 5 shop
   minutes after it was placed, and the part arrives at its time. A sister store is always on time.
   For an outside supplier, a fixed draw for the day, the job and the part decides: about one in
   five says, when it confirms, that it will be 30 to 75 minutes later, and about one in twenty
   says it cannot supply. A new time the plan can absorb is recorded as confirmed (spec 147). One
   it cannot absorb, and a refusal, wait for the service manager exactly as if the parts counter
   had recorded them. A part that will not come never arrives.
8. A request gets such news at most once.
9. What a source does is logged with the source as who did it.
10. People can still record all of it by hand. Whatever they recorded first is not done again,
    and something the day can no longer take is skipped, not tried again.
11. What happens between two looks happens in the order it would have happened, each at its own
    minute. If more is due than one look applies, the clock stops at the last of it and the next
    look carries on.

## Not in this spec

Acting on what happens (planning, ordering, re-timing) is spec 155. The clock does not start or
finish jobs: unmarked jobs follow the plan, as before (spec 139).

## Acceptance checks

`tests/test_clockwork.py`.

## Where it stands

Built.
