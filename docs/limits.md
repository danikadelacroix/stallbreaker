# Limits and what is next

What StallBreaker does not do, and where its numbers stop.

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
- A job nobody marks is taken to follow the plan. When its technician says a job is running
  over, StallBreaker gives it the extra minutes and re-times the work behind it (spec 155). A job
  that runs past its planned end without anyone saying so is shown to the service manager, and
  the planner still takes it as finished at its planned end.
- What a photo's label says is the model's reading: code checks the part against the job, not
  the words against the picture, so they are shown beside the photo for the technician to
  compare. It has been tried on a made-up label, not on photos from a real shop.
- What the sources do is simulated. On the running clock a source confirms and its part
  arrives at its time, and an outside supplier is late or refuses by a fixed draw (spec 154). In
  a dealership that news would come from the suppliers or the parts counter. With the clock
  held, a part is here only when someone says so, and a job that needs it stays waiting.
- StallBreaker acts on its own only when nothing is traded off, and what it did can be undone
  for five shop minutes (spec 155). It never approves a plan that misses a promise, moves a job,
  uses a risky source or spends above the limit, whatever the setting.
- A customer's page is a private link, not an account, and nothing is sent by text or email:
  the service manager shows the code or passes the link on (spec 156).
- Asking StallBreaker answers one question at a time, with no memory of the one before, and
  only about today in this shop (spec 157).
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
specs and where each stands is in [docs/specs](specs/README.md).
