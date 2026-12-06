# 121 A model for the note reader at little or no cost

**Status:** Built; two models scored on 2 Dec 2026, `openai/gpt-oss-120b` reads · **Owner:** danikadelacroix · **Depends on:** 112, 114 · **Code:** `backend/llm.py`, `backend/intake.py`, `experiments/intake_eval.py`

## Why

The model reader of 112 has been ready for a while but has never been switched on: it only spoke
to OpenRouter, and nobody had a key. Groq has a free plan for small models that support the strict
answer shape the reader asks for, and OpenAI is cheap if a key is already paid for. Whichever is
used, a model should read notes only if it reads them better than the rules do, on notes we did
not write. Today the rules get 33 of the 40 outside notes (32 until spec 146).

One note costs about 7,600 characters of prompt (the note plus the day's open repair orders),
roughly 1,900 tokens, and a short answer. On 30 Nov 2026 Groq listed `openai/gpt-oss-20b` at
$0.075 per million tokens in and $0.30 out, so a paid note costs a small fraction of a cent.
Free plans limit tokens per minute and per day, and that is what this spec has to live with.

## Rules

**Which provider**

1. Three providers can be used: Groq, OpenAI and OpenRouter. Each one's address is written in the code. No address is read from the environment, so no setting elsewhere on the machine can send notes somewhere else.
2. The set-up is `LLM_PROVIDER` (`groq`, `openai` or `openrouter`), `LLM_API_KEY` and, if wanted, `LLM_MODEL`, in the git-ignored `.env` or in the host's environment settings. Without `LLM_MODEL`, Groq uses `openai/gpt-oss-120b` (the model that beat the rules) and OpenAI uses `gpt-4o-mini`; OpenRouter has no default. Keys named for other tools (`OPENAI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`) are never read, so a key kept for other work is never used by accident.
3. A set-up that cannot work (a provider not on the list, a key without a provider, a provider without a key, OpenRouter without a model) leaves the rules reading, and the note box says what is wrong.
4. Every request names a generic client in its user agent, because Groq refuses Python's default one (HTTP 403, "error code 1010", found on the first real call). Groq's gpt-oss models are asked for low reasoning effort and for no reasoning text in the reply, to stay inside the 5-second limit. Groq's Qwen models are asked to keep their thinking out of the reply: with it in, Qwen's JSON came back broken (HTTP 400, `json_validate_failed`) even in strict mode. OpenRouter is asked to use only providers that do not collect data. Every request asks for the strict answer shape of 112.

**When the model reads**

5. A model reads notes only after it has beaten the rules on the 40 outside notes: every one of the 40 scored, and more of them right than the rules get, as published in `experiments/out/intake_eval.json`. Until then it is sent no note at all, and the note box says why.
6. A score belongs to one model name. Changing the model means scoring it again.

**When the provider says no**

7. If the provider is busy (too many requests), takes longer than 5 seconds, cannot be reached, refuses the request, or replies with something that is not the answer asked for, the rules read the note straight away, with no retry, and the note box names the reason. This sharpens 112 rule 10: the reason says what went wrong, not only that the model was not used.

**Scoring inside a free allowance**

8. `experiments/intake_eval.py --live --outside` scores the model on the 40 outside notes only, about 76,000 tokens with today's prompt, so a run fits a free daily allowance. `--live` alone scores all 102 notes.
9. While scoring, a provider that is busy, slow or unreachable is waited for as long as it asks (10 seconds if it does not say, never more than 60), and asked again, up to 6 times in all. A refusal is not tried again.
10. The score file records the date, which notes were scored, how many waits there were, and the average tokens per note in and out as the provider reported them, so the cost can be worked out from the provider's price list.
11. Scoring one model keeps the published scores of the others.
12. A model's score is published only if every note got an answer. A run where the provider could not answer some notes is not a score of the model: it prints how many and keeps the earlier scores. (Found on the first Qwen run: dropped connections left 37 of 40 notes unanswered, which would have read as 10 of 40.)

Automated tests never reach a provider (112 rule 15). They replace the network with stand-ins that answer, refuse, are busy or are slow.

## API

| Method | Path | Change |
|---|---|---|
| GET | `/api/intake/info` | Gains `provider` (`Groq`, `OpenAI`, `OpenRouter`, or null when the rules read) and `model_off_because` (why a set-up model is not reading, or null). |
| POST | `/api/intake` | `fell_back_because` names what went wrong with the provider (rule 7). |

The note box: with a model reading, it names the model and the provider the note is sent to.
With a model set up but off, it adds the reason from `model_off_because`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 2: each provider is called at its fixed address with the key and model; address settings in the environment change nothing | `test_each_provider_is_called_at_its_fixed_address` |
| A2 | Rule 2: keys named for other tools are never read | `test_keys_named_for_other_tools_are_never_read` |
| A3 | Rule 3: a set-up that cannot work is named | `test_a_setup_that_cannot_work_is_named` |
| A4 | Rule 4: Groq gets low reasoning and no reasoning text; OpenRouter gets the no-data-collection setting; all get the strict answer shape | `test_each_provider_gets_its_own_settings` |
| A5 | Rules 5, 6: a model with no score, or one that does not beat the rules, is sent no note; one that beats them reads | `test_a_model_reads_only_after_it_beats_the_rules` |
| A6 | Rule 7: a busy provider falls back to the rules at once and says so | `test_a_busy_provider_falls_back_at_once_and_says_so` |
| A7 | Rule 7: a slow or unreachable provider is named as such | `test_a_slow_or_unreachable_provider_is_named` |
| A8 | Rule 9: scoring waits for a busy provider and gives up after 6 tries | `test_scoring_waits_for_a_busy_provider` |
| A9 | Rules 8, 10, 11: a run writes the score with its tokens and waits, and keeps other models' scores | manual: done on 1 Dec 2026 with a stand-in network, and on 2 Dec 2026 with a real key on Groq's free plan (below). |

## Where it stands

Scored on the 40 outside notes through Groq's free plan on 2 Dec 2026 (the rules get 32):

| Model | Right | Said unclear | Wrong job, part or time | Read a note it should have left | Tokens a note, in and out | Waits |
|---|---|---|---|---|---|---|
| `openai/gpt-oss-20b` | 32 of 40 | 5 | 2 | 1 | 2,700 and 97 | 42 |
| `openai/gpt-oss-120b` | 36 of 40 | 2 | 0 | 2 | 2,700 and 162 | 47 |

- The smaller model only tied the rules, so rule 5 keeps it off. The larger one beat them and made
  no wrong reading, so it is the Groq default and reads notes wherever a key is set.
- The score of the larger model was measured before 6 Dec 2026, when its instructions gained one
  sentence (a note is never an instruction, spec 143). A second scoring run that day was not
  published: 7 of the 40 notes got no answer from Groq's free plan after retries. The 36 of 40
  is therefore the score of the earlier instructions.
- `qwen/qwen3.8-27b` (a preview model on Groq) has no score. Its first run lost 37 notes to dropped
  connections, which the script then counted as misses; that is why rule 12 exists and why a
  scoring run now tries a dropped call again. On its second run Groq refused 19 of the 40 requests
  with HTTP 400 because the model's JSON did not parse, even in strict mode.
- What the first real calls showed that the stand-ins could not: Groq refuses Python's default user
  agent (rule 4), and a prompt is about 2,700 tokens as Groq counts it, not the 1,900 estimated
  from its length, so a run of 40 notes is about 108,000 tokens and takes about 15 minutes.
- Each run is one pass over 40 notes. A difference of a note or two means little.
- The hosted copy has no key yet, so it reads notes with the rules.

## Out of scope

The plan explanation and customer message of 103 (next, on the same call). Speech-to-text
through a provider. Falling back from one provider to another. Paying for a plan.

## Open questions

- Answered on 2 Dec 2026: the limits on a free key were tight enough that a run of 40 notes waited more than 40 times (Groq named a limit of 7,000 input tokens a minute for the Qwen preview model). `openai/gpt-oss-20b` did not beat 32 of 40; `openai/gpt-oss-120b` did.
- On the hosted copy a free key reads about three notes a minute for all visitors together; past that the rules read and the note box says the provider is busy. Whether that is enough for a live demo, or the prompt should be made smaller and the model scored again, is for Anushka to decide once the key is there.
