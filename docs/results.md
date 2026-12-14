# Results, tests and experiments

Every number here was produced by the code in this repository. The shop is simulated; only the part demand history is real. What that means for reading the numbers is in [limits.md](limits.md).

## Results

### 200 seeded stalls on the simulator

12 repair orders, 4 technicians, 4 bays per day; one missing part; 4 candidate sources.
Averages per stall.

| Method | Promises missed | Late minutes | Bay blocked (min) | Jobs moved | Sourcing cost ($) | Max solve (s) |
|---|---|---|---|---|---|---|
| wait, cheapest source | 1.74 | 186.4 | 242.2 | 0.95 | 0.0 | 0.00 |
| wait, fastest source | 0.18 | 5.6 | 57.4 | 0.68 | 64.9 | 0.00 |
| rule dispatch, fastest source | 0.15 | 5.1 | 58.9 | 1.06 | 64.9 | 0.00 |
| solver, cheapest source fixed | 0.96 | 112.3 | 242.7 | 0.81 | 0.0 | 0.10 |
| solver, fastest source fixed | 0.12 | 4.2 | 59.9 | 0.53 | 64.9 | 0.09 |
| StallBreaker (joint) | 0.12 | 4.2 | 78.2 | 0.57 | 41.9 | 0.09 |

- Morning plans with a missed promise before any stall: 4 of 200.
- Joint solves proven optimal within the time cap: 200 of 200.
- Joint solver picked the fastest safe source in 136 of 200 stalls, the cheapest safe source in 12, and something in between in 52.
- Negative controls (no stall, plan must stay untouched): 200 of 200 passed.
- Every plan from every method passed the independent rule checker (validate).

Reading: picking a fast source does most of the work. Choosing source and schedule
together keeps the same number of promises as "fastest source first" while spending
about a third less on sourcing.

### Forecasting baseline on real car-parts demand

Before using the Monash Car Parts dataset (2,674 real monthly series) to judge whether a
store can safely lend a part, we reproduced the published forecasting baseline on it.

| Model | MASE, rounded to whole units (Monash setup) | Published (Monash) | MASE, not rounded |
|---|---|---|---|
| Zero forecast | 0.746 |  | 0.746 |
| ADIDA | 0.830 |  | 1.021 |
| IMAPA | 0.834 |  | 1.019 |
| TSB | 0.881 |  | 1.045 |
| SES (optimised alpha only) | 0.887 |  | 1.046 |
| SES (optimised alpha and start level, as in R) | 0.895 | 0.897 | 1.095 |
| HistoricAverage | 0.909 |  | 1.126 |
| CrostonOptimized | 1.071 |  | 1.330 |
| CrostonSBA | 1.129 |  | 1.361 |
| Naive | 1.137 |  | 1.137 |
| CrostonClassic | 1.160 |  | 1.395 |

Simple exponential smoothing reproduces the published number (0.895 against 0.897).
A forecast of zero for every part beats every model on this metric, because three
quarters of all months have no demand. So this metric cannot decide whether lending a
part is safe, which is why the app uses a shortage-risk frequency instead.

### Reading notes

112 test notes, read on the demo day at 11:00. A reading counts only if the repair order, the
part and any new arrival time all match, or if a note that cannot be read comes out as unclear.

| Reader | Our notes, used for tuning | Our notes, held out | Notes written by someone else |
|---|---|---|---|
| Plain rules | 37 of 37 | 35 of 35 | **33 of 40** |
| `openai/gpt-oss-20b` on Groq | not run | not run | **32 of 40** |
| `openai/gpt-oss-120b` on Groq | not run | not run | **36 of 40** |

The first two columns flatter the rules: the same people wrote those notes and the rules. The
last column is the one to quote. Those 40 notes were written by someone who saw only the day's
jobs and parts, and nothing is tuned on them. Of the 7 misses, 3 came out as "unclear" (a person
picks the job by hand) and 4 were wrong readings a person has to catch on the confirm card. A
model reader is scored on the same notes and has to beat 33 of 40 to be worth switching on.

Two open-weight models were scored through Groq's free plan on 2 Dec 2026. The smaller one read
fewer notes than the rules, so it would not be switched on. The larger one read 36 and never chose a wrong
job, part or time: of its 4 misses, 2 came out as "unclear" and 2 were notes it should have
left alone. It is the default model, and it reads notes wherever a key is set. A third model,
Qwen 3.8 27B, returned broken JSON for 19 of the 40 notes even in strict mode, so it has no
score: a run counts only if every note got an answer. The hosted copy has a key on the free plan. When
that plan's limit is reached it reads notes with the rules until the limit resets.

Fourteen of our notes are replies from a source and fourteen are notes as a speech engine writes
them ("ten thirteen", "10:13", "break pads"); the outside notes were written before either
could be read and were left as they were. Ten of our notes come with the technician who wrote
them ("no gasket kit on mine"), which the outside notes do not have.

### When rolling the car out pays

Stalls where the car can be made movable, planned twice: always holding the bay, then
letting the engine choose. Lift bays and how far away the part is are varied.

| Lift bays | Part at least | Stalls | Rolled out | Promises missed | Late minutes | Bay blocked (min) |
|---|---|---|---|---|---|---|
| 3 | as generated | 84 | 0 | 0.08 to 0.08 | 2.6 to 2.6 | 76 to 76 |
| 3 | 2 h away | 84 | 1 | 0.37 to 0.37 | 15.6 to 15.4 | 125 to 123 |
| 3 | 4 h away | 84 | 2 | 1.04 to 1.01 | 105.1 to 103.9 | 240 to 234 |
| 3 | 6 h away | 84 | 4 | 1.07 to 1.01 | 230.7 to 224.3 | 360 to 343 |
| 2 | as generated | 89 | 19 | 0.57 to 0.42 | 29.2 to 30.4 | 70 to 54 |
| 2 | 2 h away | 89 | 33 | 0.98 to 0.64 | 71.7 to 55.5 | 123 to 78 |
| 2 | 4 h away | 89 | 44 | 1.61 to 1.07 | 206.5 to 149.6 | 240 to 121 |
| 2 | 6 h away | 89 | 46 | 1.70 to 1.07 | 360.7 to 267.1 | 360 to 174 |

With three lift bays the next car nearly always finds another bay, so the engine almost
never rolls a car out. With two lift bays, or with the part hours away, rolling out keeps
promises that holding the bay would lose. On the 200-stall benchmark above (three lift bays,
fast sources) it was never worth it, so that table is unchanged. The roll-out and set-up
minutes per job type are our assumptions.

### Scale check

One stall per day on larger simulated shops, 20 days per size, solver capped at 5 seconds.

| Jobs | Technicians | Bays | Days | Median re-plan (s) | Slowest (s) | Proven optimal | Missed promises: solver / rule dispatch |
|---|---|---|---|---|---|---|---|
| 12 | 4 | 4 | 20 | 0.01 | 0.04 | 20 of 20 | 4 / 6 |
| 24 | 7 | 7 | 20 | 0.03 | 0.04 | 20 of 20 | 8 / 10 |
| 40 | 12 | 12 | 20 | 0.05 | 0.11 | 20 of 20 | 2 / 2 |
| 60 | 18 | 18 | 20 | 0.14 | 0.49 | 20 of 20 | 0 / 0 |

These shops are lightly loaded (few promises are at risk), and the morning plan comes from the
dispatch rule. Times were measured on one laptop and will vary from run to run.

## Running the tests and experiments

```bash
.venv/bin/python -m pytest -q                      # 357 checks
.venv/bin/python experiments/toy.py                # 8 jobs, 3 bays, one missing part
.venv/bin/python experiments/eval.py 200           # 200 seeded stalls, six methods
.venv/bin/python experiments/scale.py 20           # re-plan time on 12 to 60-job days
.venv/bin/python experiments/roll_out.py 200       # when rolling a stalled car out of its bay pays
.venv/bin/python experiments/intake_eval.py        # how well notes are read, on 102 test notes
.venv/bin/python experiments/monash_baseline.py    # forecasting baseline on real data
```

![Before and after a stall on the 8-job sample day](../experiments/out/toy_before_after.png)

What the checks cover: 17 on the day running by itself, 12 on what StallBreaker does on its own, 7 on the customer's own page, 9 on asking StallBreaker, 16 on the engine, 39 on the API, 30 on reading notes, 14 on ordered parts, 15 on visitors' own days, 10 on the handoffs between roles, 8 on what waits on each role, 9 on the words for a plan, 7 on who a plan has reached, 5 on each screen saying what is true, 4 on the people of the shop, 9 on the Today page, 7 on parts stock, 8 on the bell, 6 on customers, 6 on technicians, 6 on what re-planning saved, 11 on who may see and do what, 7 on starting and finishing a job, 9 on notes and photos, 7 on the parts counter's day, 8 on a new repair order, 8 on notes written to mislead the reader, 9 on two shops, 8 on the technician's day, 11 on new times in plain words and a part that comes early, 5 on what one person records reaching the next.
