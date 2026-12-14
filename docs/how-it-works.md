# How it works

![The parts of StallBreaker: the people, the web app, the server and its modules, the planning engine, and the data](architecture.svg)

Four kinds of people use one web app. The app talks to one Python server, which holds every
rule. For planning, the server hands the day to a separate engine built on Google OR-Tools
CP-SAT and gets plans back. Each visitor's day is a small SQLite file, saved as numbered
snapshots. The design choices, each with the alternative that was turned down, are in
[decisions.md](decisions.md).

## One missing part, call by call

![What happens when a part goes missing: the report, the parts counter's check, the plans, the approval and the part's arrival, call by call](sequence-stall-flow.svg)

## Planning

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

## Where a language model is used

`backend/llm.py`, `backend/intake.py`, `backend/words.py`, `backend/photos.py`, `backend/ask.py`

A language model has four jobs here, all with words: reading messy notes, drafting the
message to a customer whose car will be late, reading the label in a technician's photo, and
answering the service manager's questions about the day. It never chooses a source, a schedule
or a time in the plan, and it does not write the reason for a plan either.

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

Asking about the day (spec 157, `backend/ask.py`):

- The service manager's question is screened like a note first. One that reads like an
  instruction to the app, or carries a link, is refused before anything reads it.
- The model may only pick one of seven tools and what it is about (a repair order, a part, a
  technician). Code keeps the pick only where it exists today, then runs the tool on the live
  day. With no key, plain rules pick.
- The answer is worded from what the tool returned. A model's wording is kept only if every
  time, amount, percentage and repair order in it appears whole in those facts. One tool draws
  up plans to compare; no tool approves anything.

## The running day and what StallBreaker does on its own

**The clock and the sources** (`backend/clockwork.py`, spec 154)

- A running clock is kept as the shop time it ran from, the real time it ran from, and its
  speed. Nothing runs in the background: any server copy works the time out from those three
  numbers on every request, so time passing alone is never saved.
- As time passes, sources confirm orders and parts arrive. For an outside supplier a fixed draw
  for the day, the job and the part decides whether it is late or cannot supply, so the same day
  plays out the same way every time. Each such event is applied in time order and saved.

**Acting within limits** (`backend/agent.py`, spec 155)

- Each time the shop catches up with its clock, StallBreaker does at most one thing, the most
  pressing: re-time the work behind a job that runs over, order ahead what a safe source can
  bring in time within the spending limit, or draw up plans for a part that is missing.
- It carries out only a plan that trades nothing off, as decided by one small rule
  (`backend/policy.py`): no promise missed, no job moved, a safe source, within the spending
  limit, proven best, done by closing. Anything else waits for the service manager.
- What it did can be undone for five shop minutes. Undo takes back only the orders that action
  placed, and StallBreaker then leaves those parts to people.

## State and storage

**A day per visitor** (`backend/days.py`, specs 117 and 123)

- Every visitor of the hosted copy gets their own day: one SQLite file per shop. Each change
  publishes an immutable numbered snapshot to private storage with a create-only write, which
  also decides between two changes made at the same moment.
- Every request carries the version of the day its screen last saw. A change based on a screen
  that has not seen what another person did is refused with "the day changed", and the person
  looks again. Time passing never makes a screen out of date.

**Who may do what** (`backend/who.py`, specs 138 and 144)

- Every request says who is asking and for which shop. The server decides from that what the
  person is sent and may do, and refuses a person from the other shop. A customer's link
  carries only a random token; the server knows which day and car it belongs to (spec 156).

## Project layout

| Path | Purpose |
|---|---|
| `shopcore.py` | The engine: CP-SAT re-planner, two baseline schedulers, plan checker, metrics |
| `shopgen.py`, `shopviz.py` | Seeded generator of simulated days; before/after chart |
| `backend/` | FastAPI app and SQLite storage: the stall flow, sourcing and risk, the clock and the agent, notes and questions, each role's views |
| `frontend/` | React app (Vite, TypeScript): one app with a view for each role, and the customer's page |
| `experiments/` | Sample day, 200-stall benchmark, scale check, forecasting baseline, note-reading scores, with outputs in `out/` |
| `tests/` | The automated checks, one file per spec area ([results.md](results.md) has the counts) |
| `docs/specs/` | One spec per feature: numbered rules and the tests that prove them |
| `data/` | Monash Car Parts dataset (CC BY 4.0) |
