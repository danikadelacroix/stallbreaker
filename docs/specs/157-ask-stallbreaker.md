# 157 Ask StallBreaker

**Status:** Built · **Owner:** Anushka · **Depends on:** 103, 121, 143, 147, 155

## Why

The service manager's questions are short and come all day: why is this car late, what is
coming in, what does Pooja have left, where else could this part come from. Each answer is on some
page already, but finding it takes clicks the manager does not have. They can now ask in plain
words, typed or spoken, and StallBreaker answers from the live day.

## Rules

1. Only the service manager asks. A question is at most 300 characters.
2. A question is screened like a note first (spec 143): one that reads like an instruction to the
   app, or carries a link, is refused and read by nothing.
3. A reader picks one tool from a fixed list and what it is about: how the day stands, which
   promises are late or at risk, one repair order, where one part could come from, the parts on
   their way, one technician's day, or drawing up plans for a missing part. With a language model
   set up the model picks; without one, or when it fails, plain rules do. Code keeps the pick only
   where it exists today: a repair order on the day, a part that order uses, a technician of this
   shop. Anything else falls back to a tool that needs none of them. Plans are drawn up only for a
   part that is not here (short, reported missing, or ordered and not in); asked about any other
   part, the answer is about the repair order instead.
4. Code runs the tool. Tools only read the day, except drawing up plans, which saves plans to
   compare exactly as "See the plans" does (spec 118). No tool approves anything or changes the
   schedule, whatever the question says.
5. The answer is worded from what the tool returned. A model's wording is used only if every time,
   amount, percentage and repair order in it appears whole in those facts, and it names no field;
   otherwise the fixed wording is used. The answer says which reader picked the tool and who worded
   it.
6. Asking changes nothing in the day unless plans were drawn up.

## Not in this spec

A conversation with memory of earlier questions, and questions about other days or shops.

## Acceptance checks

`tests/test_ask.py`.

## Where it stands

Built.
