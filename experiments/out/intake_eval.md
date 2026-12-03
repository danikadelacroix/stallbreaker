# Reading technicians' notes

102 notes, read on the demo day at 11:00. A reading is right only if the repair order, the part and
any new arrival time all match, or if a note that cannot be read comes out as unclear.

| Reader | Our notes, used for tuning | Our notes, held out | Notes written by someone else |
|---|---|---|---|
| rules | 32 of 32 | 30 of 30 | **32 of 40** |
| model: openai/gpt-oss-20b | not run | not run | **32 of 40** |
| model: openai/gpt-oss-120b | not run | not run | **36 of 40** |

The first two columns flatter the rules reader: the same people wrote those notes and the rules. The last
column is the one to quote. Those notes were written by someone who saw only the day's jobs and parts, and
nothing is ever tuned on them. A model reads notes in the app only if it gets more of them right than the rules.

- model: openai/gpt-oss-20b on Groq, run on 2026-12-02 on the outside notes only: about 2,700 tokens in and 97 out per note, as the provider counted them; waited for a busy provider 42 times.
- model: openai/gpt-oss-120b on Groq, run on 2026-12-02 on the outside notes only: about 2,700 tokens in and 162 out per note, as the provider counted them; waited for a busy provider 47 times.
- rules, misses on outside notes: said 'unclear' 4 times (safe: a person picks the job by hand), read the wrong job, part or time 2 times, and offered to open a note it should not have 2 times (a person has to catch these on the confirm card).
- model: openai/gpt-oss-20b, misses on outside notes: said 'unclear' 5 times (safe: a person picks the job by hand), read the wrong job, part or time 2 times, and offered to open a note it should not have 1 times (a person has to catch these on the confirm card).
- model: openai/gpt-oss-120b, misses on outside notes: said 'unclear' 2 times (safe: a person picks the job by hand), read the wrong job, part or time 0 times, and offered to open a note it should not have 2 times (a person has to catch these on the confirm card).
