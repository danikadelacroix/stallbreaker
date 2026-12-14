# Why this, and not that

The main design choices in StallBreaker, each with the alternative that was turned down and
why. Where a choice was tested, the numbers are in [results.md](results.md).

## Planning

| Choice | Why | Why not the alternative |
|---|---|---|
| A constraint solver (Google OR-Tools CP-SAT) plans the day | The problem is hard rules (one technician with the skill, one bay of the right kind, no overlaps, no work before the part arrives) plus ranked goals. A solver respects every rule and says whether its answer is proven best. | Hand-written dispatch rules are fast but cannot weigh a part source against the schedule. One such rule is kept in `shopcore.py` as a baseline to measure against. |
| The solver decides, never a language model | The same day always gives the same plan, and every plan can be checked by separate code (`validate`). A promise to a customer should not depend on how a model words things that day. | A language model can double-book a bay and cannot prove anything. It is used only where the input is messy human language. |
| CP-SAT, not a genetic algorithm or a MILP solver | CP-SAT has interval and no-overlap constraints made for scheduling, reports optimality, and is free and open source. | A genetic algorithm gives no proof and needs tuning. A MILP model needs big-M constraints for no-overlap and is slower on this shape of problem. |
| The part source and the schedule are chosen in one model | The best source depends on the schedule: a faster part is worth nothing if no technician is free to use it. On 200 simulated stalls the joint choice kept as many promises as "fastest source first" at about a third less sourcing cost. | Picking the source first and scheduling second overpays for speed the schedule cannot use. |
| Goals in strict order, not a weighted sum | "Promises first, then lateness, then cost, then fewest jobs moved" is something a service manager can read and agree with. The order is a setting. | Weights such as 0.6 and 0.4 are hard to explain, and one goal can quietly buy out another. |
| A walk-in repair order is placed greedily | A new order goes in the earliest free gap and moves nothing, so a walk-in never reshuffles a day people are already working to. | Re-solving the whole day for each new order would move technicians around for small gains. |
| Lending risk from real sales history, as a plain frequency | Each part is tied to 51 months of real sales (Monash Car Parts). The risk is how often the lending store would have been asked for more than it has left in the one day before its replacement lands. Anyone can check it. | Forecasting models were tried on the same data first. Demand for parts is so sparse that a forecast of zero beats all of them on the standard metric, so a forecast cannot say whether lending is safe. |

## People and automation

| Choice | Why | Why not the alternative |
|---|---|---|
| A person approves every trade-off | A plan that misses a promise, moves a job, spends above the limit or borrows from a risky source touches customers and money. The plan lists exactly why it needs a person. | Full automation is not something a service manager would trust on day one, and should not be. |
| StallBreaker acts on its own only when nothing is traded off | It still does the legwork: it notices the problem, orders what is safe and cheap, and has the plans ready. The service manager sets how far it goes, and can undo what it did for five shop minutes. | With no autonomy nothing happens until somebody notices. With full autonomy it would approve trade-offs nobody agreed to. |
| The day advances when a screen asks, not from a background job | The app runs on serverless hosting, where nothing stays running. Any server copy works the time out from the saved clock, applies what was due, and gets the same answer. | A background worker needs an always-on server, and would be a second place where the day changes. |
| Customers get a private link, not an account | Nobody signs up for one car repair. A tracking link is what people already know from parcels. The link holds only a random token and opens one car. | An app or an account would stop most customers from ever seeing their car's status. |

## Language model

| Choice | Why | Why not the alternative |
|---|---|---|
| Plain rules first, a model second, for reading notes | The rules are free, instant and always there. A model reads notes only after it beat the rules on 40 notes written by someone else (36 against 33). With no key, a timeout or a failed check, the rules read the note and the screen says so. | A model-only reader breaks whenever the key, the network or the quota does. |
| For questions, the model picks a tool and code answers | The model is good at understanding a messy question. Code is right about the day. The model may only choose one of seven tools; code runs it, and the model's wording is kept only if every time, amount and repair order in it came from the tool. | Letting a model answer from a dump of the day produces numbers that look right and are not. |
| The reason for a plan is fixed wording, not a model's | Two models worded four real plans, and four of the eight reasons said something false about the plan while passing every check on times and numbers. A check can compare numbers; it cannot check a comparison. | A fluent wrong reason is worse than a plain right one. |
| A note is data, never an instruction | Words that speak to the reader, links, code and hidden characters are refused by plain rules before any model sees them. All 20 notes written to mislead it are refused; with that gate off, the checks behind it still left the model misled by none. | Relying on the model to ignore instructions is not a control. |

## Building it

| Choice | Why | Why not the alternative |
|---|---|---|
| SQLite, one file per shop per visitor, saved as numbered snapshots | Every visitor of the hosted copy gets a private day with no setup. A create-only write of the next version number settles two changes made at once. Only `backend/db.py` and `backend/days.py` know how the day is stored. | One shared database would let one visitor's clicks break another's day. A real dealership would use a proper database behind the same two modules. |
| Screens refresh by polling every four seconds | It works on serverless hosting, recovers by itself after a dropped connection, and a missed refresh is fixed by the next one. | Push needs a long-lived connection, which this hosting does not keep. It is the right next step on other hosting. |
| Python and FastAPI behind a React and TypeScript app | OR-Tools is a Python library, so the server is Python and the engine is one import away. TypeScript catches a wrong field at build time, in a UI with three roles sharing one day. | A second backend language between the API and the solver would add a hop and nothing else. |
| A spec with numbered rules before each feature | Each rule that matters has a test with a matching name, so "what should it do?" has one answer and two people could work without breaking each other's features. | Tests written after the code tend to describe what the code does, not what it should do. |
