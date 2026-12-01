# 103 Why this plan, and what the customer is told

**Status:** Proposed · **Owner:** danikadelacroix · **Depends on:** 004, 005, 107, 119, 121 · **Code:** `backend/words.py`, `backend/llm.py`, `frontend/src/StallCard.tsx`

## Why

The decision card is numbers and facts. A service manager wants one or two plain sentences on
why this plan and not another, and a message for the customer that can go out without being
rewritten. Both are writing, which a language model does well, and both are about a plan the
solver has already chosen and checked. The model words the plan. It never changes it.

## Rules

**What is written**

1. For a plan on the decision card the app gives: a reason, at most two sentences, on why this source and this plan; and one draft message for each customer whose promise the plan newly misses. Customers whose times still depend on another unconfirmed part get no message yet (118).
2. The words describe the plan. They never choose or change the plan, the source or any number, and the approved plan is the same with or without a model.
3. Both are shown before the manager approves, so the manager reads what the customer would be told. Nothing is sent by the app.

**Who writes**

4. With no model set up, fixed wording built from the plan's own facts is used, and the card says so.
5. With a model set up (121), one request per plan asks for the reason and the messages together. The request holds only the plan's facts: repair order, vehicle, part, each source with its time, cost, risk and why it lost, the chosen plan's numbers next to what happens if nobody re-plans, the jobs moved, and each late customer's promise and new time. There are no names or phone numbers of customers.
6. A model's text is used only if it passes these checks in code; a piece that fails is replaced by the fixed wording for that piece, and the card says why:
   - every clock time in it is a time in the facts, and every other number in it is a number in the facts;
   - every repair order it names is in the facts;
   - a customer message names that customer's repair order and new ready time, mentions no money, no other repair order and no source by name, and there is exactly one for each customer due one;
   - the reason is at most 320 characters and a message at most 400.
7. If the provider is busy, slow, unreachable or refuses, the fixed wording is used at once and the card names the reason (121 rule 7).
8. Every text carries who wrote it: the model's name, or "fixed wording". The log keeps the reason and the messages that were on the card when the plan was approved, each with who wrote it.
9. A plan's words are written once and kept with the proposal, so looking again, or another screen, does not ask the model again.
10. Automated tests never reach a provider. They use a stand-in that returns set text, including text with an invented number.

## API

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/proposals/{id}/words` | `{option}` | `{option, reason, reason_by, messages: [{ro_id, vehicle, text, written_by}], fell_back_because}` |

`409` if the proposal is no longer open, `422` for an option it does not have. `reason_by` and `written_by` are
`model: <name>` or `fixed wording`. `fell_back_because` is null unless a model was set up and some piece was not used.
The log entry of an approved plan gains `reason`, `reason_by`, and `written_by` on each customer message.

## Screen

On the decision card, the recommended plan opens with "Why this plan" and the reason. Under its
numbers, "What the customer is told" holds each draft message. A small line says who wrote them and
that times and numbers were checked against the plan. The decision log shows the reason and the
messages as approved.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 4: with no model, the reason and one message per newly late customer come from fixed wording and say so | `test_without_a_model_the_words_are_fixed_wording` (to write) |
| A2 | Rules 5, 8: a model's reason and messages that pass are used and labelled with its name | `test_a_models_words_are_used_and_labelled` (to write) |
| A3 | Rule 6: a time or number that is not in the facts throws that piece away, and only that piece | `test_an_invented_time_or_number_is_thrown_away` (to write) |
| A4 | Rule 6: a customer message with money, another repair order, the source's name, or without the new ready time is thrown away; a missing or extra message is too | `test_a_customer_message_keeps_to_its_own_repair` (to write) |
| A5 | Rule 5: the request holds the plan's facts and nothing else about a person | `test_the_model_is_given_only_the_plans_facts` (to write) |
| A6 | Rule 7: a busy provider gives fixed wording at once and the reason is named | `test_a_busy_provider_gives_fixed_wording` (to write) |
| A7 | Rule 9: the same plan's words are asked for once | `test_a_plans_words_are_written_once` (to write) |
| A8 | Rules 2, 8: approving keeps the words that were on the card in the log, and the plan is the same with and without a model | `test_the_log_keeps_the_words_and_the_plan_is_unchanged` (to write) |
| A9 | Rule 3 and the screen | manual check in a browser, written down below once done |

## Out of scope

Sending a message. A chat with the model. Scoring a model's wording on a test set (the checks
in rule 6 and a person reading it stand in for that; a scored set is a later step). Wording for
the technician or the parts counter.
