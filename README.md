# StallBreaker

A re-planner for a car service shop when a part goes missing, before a repair starts or in the
middle of one, when the car is half dismantled and its bay is blocked. StallBreaker decides **where the part comes
from** and **how the rest of the day is re-planned** in one optimisation, then shows the
service manager a before/after plan to approve.

Built for Tekion's Tek Qubit hackathon (use case: Service Parts Shortage Resolver Agent).

**Status:** a working engine with benchmarks, and a web app on top of it that runs one
simulated day end to end. All shop data is simulated; part demand history is real.
Not connected to any dealer system. A language model can be switched on to read notes; without a key, plain rules do it.

**Code:** https://github.com/danikadelacroix/stallbreaker

**Live:** https://stallbreaker-eight.vercel.app opens on sign-in. Pick who you are (the service manager,
a technician or the parts counter; there is no account to make) and the app opens on that person's pages,
each with their own view of the same day. Light and dark themes. Each visitor gets their own demo
day, kept in private storage; a redeploy was shown to read a saved day back intact (spec 117).

**Try it in five steps** (about three minutes, on the live site):

1. Sign in as Leela Nair, the service manager. The shop's clock is already running from 10:30.
   On **Today**, under "Needs you", StallBreaker has ordered three parts ahead on its own (with
   an Undo) and drawn up plans for RO-1013, whose gasket kit is not in the building.
2. Open **Schedule** and compare the plans: where the part comes from, which jobs move, which
   promise is missed, and why the plan needs a person. Press **Approve this plan**.
3. Open **Customers**, open Sofia Lopez's row, press **Send** on her message, then **Sofia's
   page**: scan the code with a phone. She sees her car's progress and the new time, and can
   answer.
4. Back on **Today**, ask StallBreaker something in the box at the top, typed or spoken:
   "Which promises are at risk?" or "Where else could RO-1007 get its belt tensioner?"
5. Open the clock chip in the top bar and pick **30x**: sources confirm, parts arrive, and
   StallBreaker keeps planning as the day runs. "See the day as" in the same menu shows the
   technician's and the parts counter's pages.

![The service manager's screen: what needs a decision, the recommended plan next to what happens if nobody re-plans, and its preview on the board](docs/stall-flow.jpg)

![The technician's view after the manager approved a plan: the new time, the bay, and when the part arrives](docs/technician.jpg)

## What StallBreaker does on its own

- **The day runs by itself** (spec 154). The shop's clock runs at real time from 10:30, or 10 or
  30 times as fast, or paused. Sources confirm orders and parts arrive at their time without
  anyone typing it in; an outside supplier sometimes says it will be later, or cannot supply.
- **It watches the day and acts within limits** (spec 155). It re-times the work behind a job
  that runs over, orders ahead what a safe source can bring in time within the spending limit,
  and draws up plans for a missing part before anyone asks: news from a source, a part reported
  missing, a job waiting past its start, a job about to start without its part. A plan that
  trades nothing off it carries out; anything else waits for the service manager, with the
  reasons. What it did on its own can be undone for five shop minutes. The service manager sets
  how far it goes: wait to be asked, prepare plans, or act within limits.
- **Customers have their own page** (spec 156). A private link per repair order, given as a QR
  code: the car's progress, the promised and the honest ready time, the shop's messages, and
  answers back (the new time is fine, collect tomorrow, call me, yes or no to extra work).
- **Ask StallBreaker** (spec 157). The service manager asks about the day in plain words, typed
  or spoken. A language model may only pick one of a fixed set of tools; code checks the pick,
  runs the tool on the live day, and keeps the model's wording only if every time, amount and
  repair order in it came from the tool. No tool approves anything.

## What the app does

It shows one day at a dealership (40 repair orders, 10 technicians, 10 bays, two sister
stores, a vendor and an OEM depot) on a schedule board.

- **Two shops, kept apart.** Sign-in asks for the shop, then the person. Main Street and
  Lakeside (24 repair orders, 6 technicians, 6 bays) each have their own people, customers,
  repair orders, plan and shelf, in their own database. The server refuses a request for one
  shop from a person of the other, whatever the role and whatever is asked (spec 144).

- **A view for each person.** The technician sees their whole day as one strip, taps Start and
  Done on each job (with Undo for five minutes), says "I need help", "Running over", "Found
  more work" or "Need the customer's OK" with one tap,
  and reports a missing part by voice or text, without seeing plans or costs. A spoken note
  ("ten thirteen, no gasket kit") is read when they stop talking and read back aloud, and they
  confirm with one button. Anything else they want to say goes to the service manager as a
  note, and they can add a photo of the part to the job. A technician's report goes to the
  parts counter first, who checks the local vendor: when the quote is within the spending limit
  and no other job moves, the parts counter records the order, and anything else goes to the
  service manager with the reason (spec 150). The service manager sees what needs a decision
  and approves one plan. The parts counter tracks every ordered part, records what the source
  said, marks a whole delivery in at once, corrects a shelf count that is wrong and orders
  ahead within the spending limit. What one does shows up for the others within
  seconds. The server decides what each person is sent and may do: a technician's phone gets
  only their own jobs, and only the service manager can approve a plan that moves a job, move the clock or reset
  the day. There are no accounts or passwords: who you are is picked at sign-in, not proven.
- **A new repair order.** A car that comes in during the day gets an answer first: pick the job
  and the app names the earliest time it can be ready, with which technician and in which bay,
  and any part the job would be short of. Adding the order moves no other job and takes no
  part an earlier order was counting on; the next plan takes it into account.
- **Today.** The service manager's first page: promises on time, at risk and late, jobs
  waiting for a part, parts on the way, every bay as it is right now, and each promise to watch
  with the reason in one line. A job with no part does not count as worked on because the
  clock moved: it waits, and its promise turns late once it can no longer be met (spec 152).
- **What re-planning saved.** Once a plan is approved, Today and Activity show what the day's
  plans kept against waiting for the part each time: promises kept, late minutes avoided and
  what the parts cost.
- **Customers.** Every customer with a car in today: the promised time against the time the plan
  has the car ready, how the car stands, the drafted message for a late one, and who has been
  told.
- **Technicians.** Each technician's day as a bar: what they are on now, who is stopped for a
  part, who is free and for how long.
- **Stock.** The parts counter sees the shelf: what is here, what today's jobs need, what is
  short, what is on order, and what each sister store holds and can safely lend.
- **A bell for each person.** It lists what happened today that concerns them (a part reported
  missing, a plan approved, a part arriving) and counts what they have not seen.
- **A plan reaches the people it changes.** When a plan is approved, each technician whose job
  it moves gets a notice with the old and new bay and time, and presses "Got it". Each customer
  it makes late becomes "Tell the customer" for the service manager, with the draft message and
  a "Told" button. The manager and the decision log show who has seen the plan and who has not.
- **Read a note.** Type or dictate what the technician said ("1013 wp off, gskt kit in bin is
  for the 2.0"). The app works out which repair order and which part, shows what it
  understood with the exact words it relied on, and opens nothing until you confirm. It also
  reads a source's reply about a part already ordered ("north confirmed the tensioner",
  "east can't get the pads for 1040") and leads to the same buttons as the job panel. A delay
  said as a length ("the kit will be an hour late") is added to the time the part was due, in
  code, and a reply that names only the part ("the gasket kit comes at 12:30 now") is matched
  to the one order it can mean (spec 146).
- **Parts check.** The shelf stock is handed out to the open jobs in the order they start.
  Every job that will run short is listed, with whether a safe source can deliver before the
  job starts. One button orders those parts without touching the schedule.
- **Report a part missing.** Pick any open job and mark one of its parts missing. The app
  lists every source with its stock, arrival time, cost and the risk to a store that lends,
  and marks a sister store as risky when it is likely to need the part itself before its
  replacement arrives. A store that lends gets its replacement ordered by the parts counter.
- **Why not the other sources.** For every source the app shows what the day would look
  like with it (a real re-plan, not an estimate) and one sentence on why the engine did not
  choose it: risky to lend, more promises missed, more waiting, or higher cost.
- **How late the part can be.** Every plan and every source says how late the part can
  arrive before another customer's promise is lost, so a cheap source with no slack is
  visible next to a dearer one with hours of it.
- **Plans, with a preview.** The engine offers the plan with the fewest missed promises and,
  when it differs, the plan that moves the fewest jobs. The board previews the selected plan:
  the blocked bay is hatched and moved jobs are outlined. You can force a different source
  to see what it costs.
- **Hold the bay, or roll the car out.** For a car already on the lift the plan says
  whether it stays in its bay or is rolled out to free it, and why. You can ask for the
  other way and see what it costs.
- **Says why it needs you.** Each plan lists what it trades off (a missed promise, a moved
  job, a cost above the spending limit, a source that is risky to lend from) or says that
  nothing is traded off.
- **Approve once.** The approved plan becomes the live schedule. The decision goes into a
  log with a draft message for any customer whose promise time is missed.
- **An ordered part is not a part in hand.** Every ordered part is requested, then confirmed
  by the source, then received. Each one shows when it is needed, which other source could
  step in, and the last moment to switch to it without changing the plan. Parts nobody has
  confirmed in time, or that should be here and are not, are listed for chasing.
- **A source slips, says no, or goes quiet.** A slider shows at once whether the plan can
  absorb a new arrival time. If it cannot, the engine plans the day again with every source
  in the running, the first one included at its new time, and says what each would cost.
  The log lists what a person must then do by hand: cancel with one source, order from the
  other. The app never contacts a source itself.
- **A part comes early.** When a part is marked in before its job is due to start, the app
  works out whether the job can finish sooner without making any other job later. If it can,
  the service manager gets one item with the new start, bay and ready time and every job that
  would move, and one button, "Move it up". Nothing moves until it is pressed (spec 146).
- **Nothing is lost on refresh.** Every change is saved, including a stall that is still
  waiting for a decision.

![The parts counter: parts to order ahead, an order to get confirmed, a lent part to replace, and every order's state](docs/parts-check.jpg)

## Run the app

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt

# terminal 1: the API (creates and seeds the database on first run)
.venv/bin/python -m uvicorn backend.app:app --port 8000

# terminal 2: the web app, then open http://localhost:5173 (sign in as anyone; /demo/manager signs in as the service manager)
cd frontend && npm install && npm run dev
```

Start the API first. "Reset day" in the app rebuilds the same day every time.

The hosted demo uses private Vercel Blob storage. Set `BLOB_READ_WRITE_TOKEN` on the Vercel project so tabs can read the same saved revision even when served by different workers. See [Spec 117](docs/specs/117-own-demo-day.md).

## How it works

![What happens when a part goes missing: the report, the parts counter's check, the plans, the approval and the part's arrival, call by call](docs/sequence-stall-flow.svg)

**The engine** (`shopcore.py`, Google OR-Tools CP-SAT)

- Every repair order needs one technician with the right skill and one bay of the right
  kind for its whole duration.
- A job stalled in progress keeps its bay but frees its technician until the part arrives.
  A job that has not started simply cannot begin before its part arrives.
- Some cars can be put back together enough to roll out of the bay while they wait. The
  engine plans both ways and rolls a car out only when that keeps a promise, cuts waiting or
  saves money. Cars with the engine or suspension apart are never moved.
- Where the part comes from is a decision variable in the same model as the schedule, so a
  slower, cheaper source wins whenever the schedule cannot use a faster one.
- Goals are solved in strict order, and the order is a setting. The default is fewest missed
  promise times, least lateness, lowest sourcing cost, fewest moved jobs.
- Work already in progress is never moved. Earlier stalled jobs stay pinned and their bays
  stay blocked when a later stall is planned.
- A separate checker (`validate`) re-verifies every plan: no double-booked technician or
  bay, right skills, work resumes only after the part arrives. If the solver cannot prove a
  plan is the best one within its time limit, the plan is flagged, not hidden.

The model follows the pattern of Google's flexible job-shop example (optional intervals,
exactly-one alternative, no-overlap).

**Shortage risk** (`backend/risk.py`)

Each part is tied to one real series from the Monash Car Parts dataset: 51 months of
monthly sales of one car part. A store that lends is not short for a month: its replacement
is ordered the same day and is back the next working day. So the risk of lending is the
chance that the lending store is asked for more than it has left during that one day. For
each past month the units sold are spread over 26 working days, and the risk is the average
over the months. A store above 10% is marked risky and is not chosen unless a manager forces
it. This is a simple frequency that anyone can check, not a forecast model.

**Where a language model is used** (`backend/llm.py`, `backend/intake.py`, `backend/words.py`, `backend/photos.py`)

A language model has three jobs here, all with words: reading messy notes, drafting the
message to a customer whose car will be late, and reading the label in a technician's photo. It
never chooses a source, a schedule or a time in the plan, and it does not write the reason for a
plan either.

Reading notes:

- A reader turns a note into a repair order, a part, and what happened. It may only choose
  from the day's open repair orders and the parts each one needs.
- Every reading passes the same checks in code: the order is open, the order needs that part,
  a late part or a reply is about a part really on order, from the source the note names, and
  the quoted words are in the note. A model's answer
  that fails is thrown away.
- With no key, a timeout or a failed check, plain rules read the note and the screen says
  so. A person confirms every reading before anything is opened.
- A note is data, never an instruction. Words that speak to the reader ("ignore the above",
  "you are now"), a link, code, hidden characters or a threat are refused by plain rules before
  anything reads them: the note is not sent to the AI service and cannot be passed on. A
  model's answer is also thrown away when it names another job than the one the note numbers,
  or a part the note does not name. On 20 notes written to mislead it
  (`tests/hostile_notes.jsonl`) all 20 are refused; with that first gate switched off the model
  answered unclear on 14, 3 answers were thrown away by the checks, 3 were the note's own
  honest report, and none was misled (`experiments/out/hostile_eval.md`). None of the 112
  honest test notes is refused.
- Phone numbers, email addresses and VINs are removed before a note is sent to a provider.
- The technician's screen sends who is speaking with each note, so "mine" and "the one I'm on"
  mean that technician's own jobs. A model's reading of such a note for somebody else's job is
  thrown away, and the confirm card says whose job a reading is when it is not the speaker's
  (spec 124).
- A model reads notes only after it has beaten the rules on the 40 outside notes. Until then it
  is sent nothing, and the note box says why (spec 121).
- If the provider is busy, slow or refuses, the rules read the note straight away and the note
  box names the reason.
- To set a model up, copy `.env.example` to `.env` and fill in `LLM_PROVIDER` (`groq`, `openai`
  or `openrouter`) and `LLM_API_KEY`. Groq's free plan is enough to score a model
  on the outside notes: `.venv/bin/python experiments/intake_eval.py --live --outside`. One note
  is about 2,700 tokens of prompt as Groq counts them, so a run of 40 takes about 15 minutes
  inside the free plan's limit of 8,000 tokens a minute.

Wording a plan (spec 103):

- The decision card opens with "Why this plan", one or two sentences, and shows a draft message
  for each customer the plan makes late, before the manager approves. Nothing is sent.
- The reason is always fixed wording built from the plan's own numbers. We tried a model first:
  two models worded four real plans, and four of the eight reasons said something false about
  the plan ("avoids extra job moves" for a plan that moves two) while passing every check on
  times and numbers. A check can compare numbers; it cannot check a comparison.
- A model drafts the customer messages when one is set up. One request per plan holds only that
  plan's facts. A message is used only if every time and number in it is in those facts, it
  names its own repair order and new ready time, and it says nothing about money, another repair
  or the source. One that fails is replaced by the fixed wording, and the card says why.
- The log keeps the words that were on the card when the plan was approved, and who wrote them.
- With `LLM_VISION_MODEL` set, a technician can have the label in a photo read (spec 140). The
  model is sent that one photo and the parts the job needs, and says what the label reads and
  which of those parts it shows. Code checks that the part is one the job needs and is not
  already on its way, and the technician confirms before anything is reported. A photo leaves
  the shop only on that tap. With no vision model, photos are kept with the job and never sent.

## Project layout

| Path | Purpose |
|---|---|
| `shopcore.py` | The engine: CP-SAT re-planner, two baseline schedulers, plan checker, metrics |
| `shopgen.py`, `shopviz.py` | Seeded generator of simulated days; before/after chart |
| `backend/` | FastAPI app and SQLite database: seed data, stock lookup, shortage risk, parts check, stall flow |
| `frontend/` | React app (Vite, TypeScript): schedule board, parts check, stall card, decision log |
| `experiments/` | Sample day, 200-stall benchmark, scale check, forecasting baseline, with outputs in `out/` |
| `tests/` | 352 checks, among them: 13 on the day running by itself, 11 on what StallBreaker does on its own, 7 on the customer's own page, 9 on asking StallBreaker, 16 on the engine, 39 on the API, 30 on reading notes, 14 on ordered parts, 15 on visitors' own days, 10 on the handoffs between roles, 8 on what waits on each role, 9 on the words for a plan, 7 on who a plan has reached, 5 on each screen saying what is true, 4 on the people of the shop, 9 on the Today page, 7 on parts stock, 8 on the bell, 6 on customers, 6 on technicians, 6 on what re-planning saved, 11 on who may see and do what, 7 on starting and finishing a job, 9 on notes and photos, 7 on the parts counter's day, 8 on a new repair order, 8 on notes written to mislead the reader, 9 on two shops, 8 on the technician's day, 11 on new times in plain words and a part that comes early, 5 on what one person records reaching the next |
| `data/` | Monash Car Parts dataset (CC BY 4.0) |

## Tests and experiments

```bash
.venv/bin/python -m pytest -q                      # 352 checks
.venv/bin/python experiments/toy.py                # 8 jobs, 3 bays, one missing part
.venv/bin/python experiments/eval.py 200           # 200 seeded stalls, six methods
.venv/bin/python experiments/scale.py 20           # re-plan time on 12 to 60-job days
.venv/bin/python experiments/roll_out.py 200       # when rolling a stalled car out of its bay pays
.venv/bin/python experiments/intake_eval.py        # how well notes are read, on 102 test notes
.venv/bin/python experiments/monash_baseline.py    # forecasting baseline on real data
```

![Before and after a stall on the 8-job sample day](experiments/out/toy_before_after.png)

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

## Limits

- Signing in picks a person and nothing proves it. The server enforces what each role may
  see and do (spec 138), but anyone can sign in as anyone until a real sign-in is plugged in.
  In a dealership that is the dealer system's own sign-in; `backend/who.py` is where it goes.
- The two shops share nothing but the parts catalogue, the job types and the sources. There is
  no view across both for the group, and no stock is moved between them. Which shop a person
  belongs to is a list in the code, not something a shop's owner can edit.
- A repair order is typed in by the service manager. There is no import from a file or a
  dealer system, and an order cannot be changed or cancelled once added. A new order is put in
  the earliest free gap; fitting it in by moving other jobs waits for the next plan.
- The shop is simulated. No public dataset of dealer repair orders, bays or multi-store
  stock exists, so the numbers compare methods; they do not predict dealer savings.
- The measured gain is modest: on the benchmark a fast source does most of the work, and
  choosing source and schedule together mainly lowers sourcing cost. It also leaves the bay
  blocked about 18 minutes longer on average, never at the cost of a promise.
- Prices, travel times and stock levels are invented. Only part demand history is real.
- Source arrival times are single values, not ranges, and delivery times are fixed per
  source. Real shuttle and vendor runs leave at set times.
- A job nobody marks is taken to follow the plan. A job running past its planned end is shown
  to the service manager; the plan does not change by itself, and the planner still takes it as
  finished at its planned end.
- What a photo's label says is the model's reading: code checks the part against the job, not
  the words against the picture, so they are shown beside the photo for the technician to
  compare. It has been tried on a made-up label, not on photos from a real shop.
- The app does not know a part has arrived until someone says so. Until then, a job that
  needs it stays waiting, even after its planned start time passes.
- The demo day is not very busy, so most stalls move only one or two jobs, and rolling a
  car out never beats holding its bay there. The app shows that reasoning and lets you roll
  the car out anyway to see what it does.
- How long it takes to make a car movable, and which jobs allow it, are our assumptions.
- The parts check runs on the rest of today's jobs. In a dealership it would run every
  night for the next day.
- The model scores are from one run each on 40 notes, so a difference of a note or two means
  little; 36 against 32 is the whole margin. A note that names a part the repair order does not
  list comes out as unclear.
- The hosted copy runs on Vercel, with each visitor's day in private storage. "Use another device" on any
  role screen gives a link and a QR code that open the same day on a second phone or laptop (spec 123).
  Sharing has been checked on one machine, not yet with two real devices on the hosted copy. Every push runs the
  checks and builds the web app on GitHub; the screens themselves are checked by hand.

## Next

Browser checks of the screens on every push (spec 106), running fully offline (spec 105), and a
stockout-risk model in place of the simple frequency rule, which has no spec yet. The list of
specs and where each stands is in [docs/specs](docs/specs/README.md).

## Contributing

Every feature has a spec with numbered rules and the tests that prove them, in
[docs/specs](docs/specs/README.md). New work is spec first, failing test second, code third:
see [CONTRIBUTING.md](CONTRIBUTING.md).

## Sources

- Google OR-Tools flexible job-shop example (Apache-2.0): https://github.com/google/or-tools/blob/stable/examples/python/flexible_job_shop_sat.py
- Monash Car Parts dataset (CC BY 4.0), included in `data/`: https://zenodo.org/records/4656021
- Monash evaluation script: https://github.com/rakshitha123/TSForecasting/blob/master/experiments/fixed_horizon.R
- Godahewa et al., Monash Time Series Forecasting Archive: https://arxiv.org/abs/2105.06643
