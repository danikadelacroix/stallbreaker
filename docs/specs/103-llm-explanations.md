# 103 Why this plan, and what the customer is told

**Status:** Built; the reason is fixed wording, and a real model drafts the customer messages · **Owner:** danikadelacroix · **Depends on:** 004, 005, 107, 119, 121 · **Code:** `backend/words.py`, `backend/llm.py`, `frontend/src/StallCard.tsx`

## Why

The decision card is numbers and facts. A service manager wants one or two plain sentences on
why this plan and not another, and a message for the customer that can go out without being
rewritten. Both are about a plan the solver has already chosen and checked. The reason is a
claim about the plan, so it is built from the plan's own numbers. The message is tone, which a
language model does well, so a model may write it. Neither ever changes the plan.

## Rules

**What is written**

1. For a plan on the decision card the app gives: a reason, at most two sentences, on why this source and this plan; and one draft message for each customer whose promise the plan newly misses. Customers whose times still depend on another unconfirmed part get no message yet (118).
2. The words describe the plan. They never choose or change the plan, the source or any number, and the approved plan is the same with or without a model.
3. Both are shown before the manager approves, so the manager reads what the customer would be told. Nothing is sent by the app.

**Who writes**

4. The reason is always fixed wording built from the plan's own facts, so it is true by construction. A model never writes it (see "What the first real runs showed"). With no model set up, the customer messages are fixed wording too, and the card says so.
5. With a model set up (121), one request per plan asks for the customer messages, and a plan that makes no customer late asks for nothing. The request holds only the plan's facts: repair order, vehicle, part, each source with its time, cost, risk and why it lost, the chosen plan's numbers next to what happens if nobody re-plans, the jobs moved, and each late customer's promise and new time. There are no names or phone numbers of customers.
6. A model's message is used only if it passes these checks in code; one that fails is replaced by the fixed wording for that customer, and the card says why:
   - every clock time in it is a time in the facts, and every other number in it is a number in the facts;
   - it names that customer's repair order and new ready time, and no other repair order;
   - it mentions no money and no source by name;
   - there is exactly one for each customer due one, and it is at most 400 characters.
7. If the provider is busy, slow, unreachable or refuses, the fixed wording is used at once and the card names the reason (121 rule 7).
8. Every text carries who wrote it: the model's name, or "fixed wording". The log keeps the reason and the messages that were on the card when the plan was approved, each with who wrote it.
9. A plan's words are written once and kept with the proposal, so looking again, or another screen, does not ask the model again.
10. Automated tests never reach a provider. They use a stand-in that returns set text, including text with an invented number.

## API

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/proposals/{id}/words` | `{option}` | `{option, reason, reason_by, messages: [{ro_id, vehicle, text, written_by}], fell_back_because}` |

`409` if the proposal is no longer open, `422` for an option it does not have. `reason_by` is always `fixed wording`;
`written_by` is `model: <name>` or `fixed wording`. `fell_back_because` is null unless a model was set up and a message of its was not used.
The log entry of an approved plan gains `reason`, `reason_by`, and `written_by` on each customer message.

## Screen

On the decision card, the recommended plan opens with "Why this plan" and the reason. Under its
numbers, "What the customer is told" holds each draft message. A small line says who wrote the
messages and, for a model, that their times and numbers were checked against the plan. The decision log shows the reason and the
messages as approved.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 4: with no model, the reason and one message per newly late customer come from fixed wording and say so | `test_without_a_model_the_words_are_fixed_wording` |
| A2 | Rules 4, 5, 8: a model's messages that pass are used and labelled with its name; the reason stays fixed wording whatever the model returns | `test_a_models_messages_are_used_and_the_reason_stays_fixed` |
| A3 | Rule 6: a message with a time or number that is not in the facts is thrown away | `test_an_invented_time_or_number_is_thrown_away` |
| A10 | Rule 5: a plan that makes no customer late asks the model nothing | `test_a_plan_with_nobody_to_tell_asks_the_model_nothing` |
| A4 | Rule 6: a customer message with money, another repair order, the source's name, or without the new ready time is thrown away; a missing or extra message is too | `test_a_customer_message_keeps_to_its_own_repair` |
| A5 | Rule 5: the request holds the plan's facts and nothing else about a person | `test_the_model_is_given_only_the_plans_facts` |
| A6 | Rule 7: a busy provider gives fixed wording at once and the reason is named | `test_a_busy_provider_gives_fixed_wording` |
| A7 | Rule 9: the same plan's words are asked for once | `test_a_plans_words_are_written_once` |
| A8 | Rules 2, 8: approving keeps the words that were on the card in the log, and the plan is the same with and without a model | `test_the_log_keeps_the_words_and_the_plan_is_unchanged` |
| A9 | Rule 3 and the screen | manual check, below |

## Manual check (2 Dec 2026, local, Chrome)

- No model set up, phone width (375 px): the recommended plan opens with "Why this plan" and the fixed
  reason ("Local vendor gets the water pump gasket kit here at 11:30, the earliest any safe source can…"),
  the draft message for RO-1013 sits under the facts, and the line under it says "Fixed wording, built
  from the plan."
- A stand-in model in place of a provider (a local script, no provider reached), wide screen, while a
  model still wrote the reason too: its reason and message showed on the card, and after approving, the
  decision log showed the same words, each marked "model: demo stand-in". The card's buttons wait until
  the words are back.

## What the first real runs showed (2 Dec 2026)

Two models on Groq (`openai/gpt-oss-20b` and `openai/gpt-oss-120b`) each worded the same four plans of
the demo day: RO-1013's missing gasket kit and RO-1017's refused tensioner, two plans each.

- All eight reasons passed every check in rule 6: no invented time, number or repair order. Four of
  them still said something false about the plan: three of the smaller model's four, one of the
  larger model's. One said a plan "avoids extra job moves" when it moves two jobs. One said the plan
  with 100 more late minutes "adds fewer late minutes". One called a source "the only source" that
  missed no promise when another did the same. The checks compare numbers; they cannot check a
  comparison. So the reason is no longer written by a model (rule 4).
- Both models left the repair order out of the customer message ("Your 2020 Ford Explorer will now
  be ready at 14:30, instead of the promised 14:00"). The check caught it and the fixed wording was
  used. The request now asks for the repair order in so many words, with an example, and for the
  reason the car is late.
- After that change (3 Dec 2026), `openai/gpt-oss-120b` drafted ten messages across five real plans of
  the demo day and all ten passed the checks, each in about a second and about 1,100 tokens. One reads:
  "Your 2020 Ford Explorer (RO-1013) is delayed because a part for the repair has to be brought in.
  It will now be ready at 14:30, later than the promised 14:00. We apologize for the inconvenience."
- In the browser with the real model (3 Dec 2026): the card shows the fixed reason under "Why this plan,
  from the plan's own numbers", the model's message under "What the customer is told", and "Message
  drafted by openai/gpt-oss-120b. Every time and number in it was checked against the plan."

## Where it stands

The hosted copy has no key yet, so it shows fixed wording throughout. Once `LLM_PROVIDER` and
`LLM_API_KEY` are set (121), a model drafts the customer messages straight away: unlike the note
reader, a message has no score to beat first, because it is checked against the plan and a person
reads it before it goes anywhere.

On the live site, 6 Dec 2026, with the key set: reporting the water pump gasket kit missing on
RO-1013 and asking for the words of the recommended plan gave a customer message marked as
written by the model in about one second. It named the vehicle, the order, the new ready time
of 14:30 and the promised 14:00, all as the plan has them. The reason stayed fixed wording.

## Out of scope

Sending a message. A chat with the model. Scoring a model's wording on a test set (the checks
in rule 6 and a person reading it stand in for that; a scored set is a later step). Wording for
the technician or the parts counter.
