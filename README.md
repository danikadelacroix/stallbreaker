# StallBreaker

**An operations agent for a car service shop.** When a part goes missing, StallBreaker picks
where the part comes from and re-plans the rest of the day in one optimisation. It acts on its
own when nothing is traded off, asks a person when something is, and keeps the customer informed.

[![checks](https://github.com/danikadelacroix/stallbreaker/actions/workflows/tests.yml/badge.svg)](https://github.com/danikadelacroix/stallbreaker/actions/workflows/tests.yml) ![tests](https://img.shields.io/badge/tests-357%20passing-2f8f5b) ![python](https://img.shields.io/badge/python-3.12-3776ab) ![react](https://img.shields.io/badge/react-19-149eca) ![solver](https://img.shields.io/badge/solver-OR--Tools%20CP--SAT-ff5a1f) [![license](https://img.shields.io/badge/license-MIT-615b50)](LICENSE)

**[Try the live demo](https://stallbreaker-eight.vercel.app)**: no account, about three minutes.
[What to click](#try-it-in-three-minutes) is below.

![StallBreaker in seven steps: it orders ahead and draws up plans on its own, the service manager approves one, the customer sees the new time on her phone, and a question about the day is answered](docs/demo.gif)

## The problem

A service shop promises every customer a time, and plans the day around those promises: which
technician, which bay, when. Then one part is not on the shelf. The job stops, the car may
already be taken apart and blocking its bay, and every job queued behind it slips. Most shops
sort this out with phone calls and a whiteboard.

## What it does

- **Re-plans the day around the missing part.** It lists every place the part can come from,
  with arrival time, cost and the risk to a store that lends it, then chooses the source and
  the new schedule together. The service manager sees the plan next to what happens if nobody
  re-plans, and approves once.
- **Acts within limits.** The shop's day runs by itself. StallBreaker orders ahead what is safe
  and cheap, re-times the work behind a job that runs over, and has plans ready before anyone
  asks. It carries out only what trades nothing off, and that can be undone.
- **Gives each person their own view.** Service manager, technician (on a phone) and parts
  counter share one day. What one does shows up for the others within seconds.
- **Keeps the customer in the loop.** A private link shows the customer where their car is and
  the honest ready time, and lets them answer: fine, tomorrow, call me, yes or no to extra work.
- **Answers questions about the day.** "Which promises are at risk?", typed or spoken. A
  language model picks the tool; code answers from the live day and checks every number.

<table>
<tr>
<td width="50%"><img src="docs/today.jpg" alt="The service manager's Today page: the Ask box, what needs a decision, and what StallBreaker did on its own"></td>
<td width="50%"><img src="docs/decision.jpg" alt="The decision: the recommended plan, what it trades off, and the board with the moved jobs"></td>
</tr>
<tr>
<td>Today: what needs the service manager, and what StallBreaker already did.</td>
<td>The decision: where the part comes from, what moves, and why it needs a person.</td>
</tr>
</table>
<p align="center">
<img src="docs/customer-page.jpg" width="260" alt="The customer's own page on a phone: progress, the new ready time, the shop's message and three answers">
&nbsp;&nbsp;&nbsp;
<img src="docs/technician.jpg" width="260" alt="The technician's phone: the changed plan for their job and their day as one strip">
</p>
<p align="center">The customer's own page, and the technician's phone.</p>

## Try it in three minutes

On the [live demo](https://stallbreaker-eight.vercel.app):

1. Sign in as **Leela Nair**, the service manager. The clock is already running from 10:30. On
   **Today**, StallBreaker has ordered three parts ahead on its own (with an Undo) and drawn up
   plans for RO-1013, whose gasket kit is not in the building.
2. Open **Schedule**, compare the plans, and press **Approve this plan**.
3. Open **Customers**, open Sofia Lopez's row, press **Send**, then **Sofia's page**. Scan the
   code with a phone: she sees the new time and can answer.
4. Back on **Today**, ask something in the box at the top: "Where else could RO-1007 get its
   belt tensioner?"
5. Open the clock in the top bar and pick **30x** to watch sources confirm and parts arrive.
   "See the day as" in the same menu shows the technician's and the parts counter's pages.

## How it works

![The parts of StallBreaker: the people, the web app, the server and its modules, the planning engine, and the data](docs/architecture.svg)

- **One model for the source and the schedule.** The engine (`shopcore.py`) is a Google
  OR-Tools CP-SAT model. Where the part comes from is a decision variable next to every job's
  technician, bay and start time, so a slower, cheaper source wins whenever the schedule cannot
  use a faster one. Goals are solved in strict order: fewest missed promises, least lateness,
  lowest cost, fewest jobs moved. Separate code (`validate`) re-checks every plan, and a plan
  the solver could not prove best says so.
- **An agent with limits.** One small rule (`backend/policy.py`) decides whether a plan trades
  anything off. If it does not, StallBreaker carries it out and offers an Undo. If it does, the
  plan waits for the service manager with the reasons listed. The manager sets how far it goes.
- **A language model on a short lead.** It reads messy notes, drafts customer messages and
  picks a tool for a question. It never chooses a source, a time or a schedule. Every answer is
  checked in code against the day's facts, text that tries to instruct it is refused before it
  is read, and with no key plain rules take over.
- **Built for serverless hosting.** Each visitor's day is a SQLite file saved as immutable
  numbered snapshots. Any server copy works the shop's time out from the saved clock, so time
  passing costs nothing, and a change made from an out-of-date screen is refused.
- **Spec first.** Every feature starts as a spec with numbered rules and the tests that prove
  them: 63 specs, and 357 checks that run on every push.

More: [how it works](docs/how-it-works.md) · [why this, and not that](docs/decisions.md) ·
[every feature](docs/features.md)

## Results

200 simulated stalls (12 repair orders, 4 technicians, 4 bays, 4 candidate sources), averages
per stall:

| Method | Promises missed | Sourcing cost |
|---|---|---|
| Wait for the cheapest part, no re-plan | 1.74 | $0 |
| Take the fastest part, no re-plan | 0.18 | $64.9 |
| Re-plan, with the fastest part fixed | 0.12 | $64.9 |
| **StallBreaker: source and schedule together** | **0.12** | **$41.9** |

- All 200 plans were proven optimal within the time cap and passed the independent checker.
- A re-plan of a 60-job day takes a median of 0.14 seconds.
- Reading notes written by someone else: plain rules got 33 of 40, the model 36 of 40. All 20
  notes written to mislead the reader were refused.

The honest reading: a fast source does most of the work. Choosing the source inside the same
model keeps as many promises as re-planning around the fastest part, and spends about a third
less on sourcing. The
shop is simulated, so these numbers compare methods; they do not predict a dealer's savings.
Every table is in [results](docs/results.md).

## Built with

| Part | Technology |
|---|---|
| Planning engine | Python, Google OR-Tools CP-SAT |
| Server | FastAPI, SQLite, one serverless function on Vercel |
| Web app | React 19, TypeScript, Vite |
| Language model (optional) | Groq, OpenAI or OpenRouter over HTTPS; plain rules without a key |
| Storage | Private Vercel Blob, one immutable snapshot per change |
| Checks | pytest, GitHub Actions on every push |

## Run it locally

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt

# terminal 1: the API (creates and seeds the database on first run)
.venv/bin/python -m uvicorn backend.app:app --port 8000

# terminal 2: the web app, then open http://localhost:5173
cd frontend && npm install && npm run dev
```

No key is needed. To switch a language model on, copy `.env.example` to `.env` and fill it in.
Tests: `.venv/bin/python -m pytest -q` (about 20 minutes).

## Limits

- The shop, its people, prices and sources are simulated. Only the part demand history is real
  (51 months of sales per part, Monash Car Parts).
- It is not connected to a dealer system. Repair orders, stock and sign-in would come from one.
- Signing in picks a person and nothing proves it. The server still enforces what each role may
  see and do.
- The measured gain is modest and mainly in sourcing cost.
- The screens are checked by hand. The automated checks cover the engine and the API.

The full list is in [limits](docs/limits.md).

## Who built it

[Anushka Rajput](https://github.com/danikadelacroix) and
[Anjali Rajput](https://github.com/anjalirajputgithub), in about three weeks. StallBreaker began
as an entry to Tekion's Tek Qubit hackathon in November 2026 (problem statement: Service Parts
Shortage Resolver Agent). How we work is in [CONTRIBUTING.md](CONTRIBUTING.md): spec first,
failing test second, code third.

## Sources and license

- Google OR-Tools flexible job-shop example (Apache-2.0): https://github.com/google/or-tools/blob/stable/examples/python/flexible_job_shop_sat.py
- Monash Car Parts dataset (CC BY 4.0), included in `data/`: https://zenodo.org/records/4656021
- Monash evaluation script: https://github.com/rakshitha123/TSForecasting/blob/master/experiments/fixed_horizon.R
- Godahewa et al., Monash Time Series Forecasting Archive: https://arxiv.org/abs/2105.06643

The code is under the [MIT license](LICENSE). The dataset in `data/` keeps its own license.
