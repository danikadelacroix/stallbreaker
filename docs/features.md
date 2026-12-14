# What StallBreaker does

Everything the app does, feature by feature. The short version is in the [README](../README.md); the rules behind each feature are in the [specs](specs/README.md).

![The service manager's Today page: the Ask box, what needs a decision, and what StallBreaker did on its own](today.jpg)

## On its own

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

![The customer's own page on a phone: where the car is, the new time, the shop's message and the answers](customer-page.jpg)

## For the people in the shop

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
  has the car ready, how the car stands, the drafted message for a late one, who has been
  sent it, and the link to each customer's own page.
- **Technicians.** Each technician's day as a bar: what they are on now, who is stopped for a
  part, who is free and for how long.
- **Stock.** The parts counter sees the shelf: what is here, what today's jobs need, what is
  short, what is on order, and what each sister store holds and can safely lend.
- **A bell for each person.** It lists what happened today that concerns them (a part reported
  missing, a plan approved, a part arriving) and counts what they have not seen.
- **A plan reaches the people it changes.** When a plan is approved, each technician whose job
  it moves gets a notice with the old and new bay and time, and presses "Got it". Each customer
  it makes late becomes "Tell the customer" for the service manager, with the draft message and
  a "Send" button, which puts the message on the customer's own page. The manager and the decision log show who has seen the plan and who has not.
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


![The parts counter: what to order ahead, what to get confirmed, a lent part to replace, and every order's state](parts-counter.jpg)
