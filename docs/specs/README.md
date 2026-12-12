# Specs

Each feature of StallBreaker has a spec here: what it must do, written as numbered rules, and
the acceptance checks that prove it. A rule that matters has a test with a matching name.

New work starts here. Write or update the spec, get it reviewed, then write the failing test,
then the code. See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the full loop.

## Index

| Spec | Status | Tests |
|---|---|---|
| [001 Re-planning engine](001-engine.md) | Built | `tests/test_stallbreaker.py` |
| [002 Demo day and API basics](002-demo-day-and-api.md) | Built | `tests/test_api.py` |
| [003 Parts check](003-parts-check.md) | Built | `tests/test_api.py` |
| [004 Missing part](004-missing-part.md) | Built | `tests/test_api.py` |
| [005 Late part](005-late-part.md) | Built | `tests/test_api.py` |
| [006 Web app](006-web-app.md) | Built | manual checks (no UI tests yet) |
| [101 Results page](101-results-page.md) | Not planned | |
| [102 Busy demo day](102-busy-day.md) | Not planned | |
| [103 Why this plan, and what the customer is told](103-llm-explanations.md) | Built; a real model drafts the customer messages | `tests/test_words.py`, manual checks |
| [104 Every demo case solves](104-every-case-solves.md) | Fast version built | `tests/test_api.py` |
| [105 Run anywhere: deployed and offline](105-deploy-and-offline.md) | Proposed | |
| [106 UI tests](106-ui-tests.md) | Proposed | |
| [107 Why not this source?](107-why-not-this-source.md) | Built | `tests/test_api.py` |
| [108 How late can the part be?](108-how-late-can-the-part-be.md) | Built | `tests/test_api.py` |
| [109 Hold the bay, or roll the car out?](109-hold-or-release-the-bay.md) | Built | `tests/test_stallbreaker.py`, `tests/test_api.py` |
| [110 Substitute part numbers](110-substitute-parts.md) | Not planned | |
| [111 Act alone, or ask](111-act-alone-or-ask.md) | Rule 3 built; acting alone not planned | `tests/test_api.py` |
| [112 Read the note](112-read-the-note.md) | Built; a model beat the rules on the outside notes (121) | `tests/test_intake.py` |
| [113 A source is a claim until the part is here](113-a-source-is-a-claim.md) | Built | `tests/test_claims.py` |
| [114 Read a source's reply](114-read-a-source-reply.md) | Built | `tests/test_intake.py` |
| [115 Landing page, light and dark theme](115-landing-page-and-theme.md) | Built | manual checks |
| [116 Role views and voice](116-role-views.md) | Built | manual checks |
| [117 Each visitor's own demo day](117-own-demo-day.md) | Built | `tests/test_days.py` |
| [118 Fixes from the prototype audit](118-audit-fixes.md) | Built | `tests/test_handoffs.py` |
| [119 The service manager's screen](119-manager-screen.md) | Built | manual checks |
| [120 Voice that works: spoken numbers and a spoken read-back](120-voice.md) | Built; a real voice still to try | `tests/test_intake.py` |
| [121 A model for the note reader at little or no cost](121-model-providers.md) | Built; two models scored, one reads | `tests/test_intake.py`, `experiments/out/intake_eval.md` |
| [122 One rail for the three roles](122-role-rail.md) | Built | `tests/test_roles.py`, manual checks |
| [123 One day on several devices, and storage read only when needed](123-one-day-several-devices.md) | Built; two real devices on the hosted copy still to try | `tests/test_days.py`, manual checks |
| [124 The reader knows who is speaking](124-who-is-speaking.md) | Built | `tests/test_intake.py`, manual checks |
| [125 The people a plan changes are told](125-the-people-a-plan-changes-are-told.md) | Built | `tests/test_told.py`, manual checks |
| [126 Reports and supplier replies that hold](126-reports-and-supplier-replies-that-hold.md) | Built (Anjali Rajput) | `tests/test_claims.py`, `tests/test_days.py`, `tests/test_handoffs.py` |
| [127 The day reads true from start to end](127-the-day-reads-true-end-to-end.md) | Built | `tests/test_reads_true.py`, manual checks |
| [128 A front page that shows the product instead of explaining it](128-a-front-page-that-reads-like-the-product.md) | Replaced by 130 | |
| [129 The people of the shop have names](129-the-people-of-the-shop-have-names.md) | Built | `tests/test_people.py` |
| [130 Sign in, then an app with pages](130-sign-in-and-an-app-with-pages.md) | Built | manual checks |
| [131 Screens that do not explain themselves](131-screens-that-do-not-explain-themselves.md) | Built | manual checks |
| [132 Today: the service manager's first page](132-today-the-service-managers-first-page.md) | Built | `tests/test_today.py` |
| [133 Parts stock](133-parts-stock.md) | Built | `tests/test_stock.py` |
| [134 A bell that tells each person what happened](134-a-bell-that-tells-each-person-what-happened.md) | Built | `tests/test_feed.py` |
| [135 Customers: who is waiting, and who has been told](135-customers-who-is-waiting-and-who-has-been-told.md) | Built | `tests/test_customers.py` |
| [136 Technicians: who is on what, and who is free](136-technicians-who-is-on-what-and-who-is-free.md) | Built | `tests/test_technicians.py` |
| [137 What re-planning saved today](137-what-re-planning-saved-today.md) | Built | `tests/test_impact.py` |
| [138 Each person gets their own](138-each-person-gets-their-own.md) | Built | `tests/test_who.py` |
| [139 A job is started and finished by a person](139-a-job-is-started-and-finished-by-a-person.md) | Built | `tests/test_marks.py` |
| [140 A note or a photo for the service manager](140-a-note-or-a-photo-for-the-service-manager.md) | Built | `tests/test_notes_photos.py` |
| [141 The parts counter's day](141-the-parts-counters-day.md) | Built | `tests/test_parts_day.py` |
| [142 A new repair order, and when it can be ready](142-a-new-repair-order.md) | Built | `tests/test_new_order.py` |
| [143 A note is data, never an instruction](143-a-note-is-data-never-an-instruction.md) | Built | `tests/test_guard.py` |
| [144 Two shops](144-two-shops.md) | Built | `tests/test_shops.py` |
| [145 The technician's day: take it back, say more, see it all](145-the-technicians-day.md) | Built | `tests/test_tech_day.py` |
| [146 A new time said in plain words, and a part that comes early](146-a-new-time-and-an-early-part.md) | Built | `tests/test_early.py` |
| [147 What one person records reaches the next, and the screens agree](147-what-one-person-records-reaches-the-next.md) | Built | `tests/test_trust.py` |
| [148 Less on the page](148-less-on-the-page.md) | Built | manual |
| [149 The front door](149-the-front-door.md) | Built | manual |
| [150 Parts counter first for technician shortages](150-parts-first.md) | Built | `tests/test_parts_first.py` |
| [151 Lending risk over the restock day, and "your part is here"](151-lending-risk-and-part-here.md) | Built | `tests/test_lending.py` |
| [152 The clock does not do the work](152-the-clock-does-not-do-the-work.md) | Built | `tests/test_clock.py` |
| [153 Late jobs, screens that agree, less to read](153-late-jobs-and-screens-that-agree.md) | Built | `tests/test_loose_ends.py` |
| [154 The day runs by itself](154-the-day-runs-by-itself.md) | Built | `tests/test_clockwork.py` |
| [155 StallBreaker acts within limits](155-stallbreaker-acts-within-limits.md) | Built | `tests/test_agent.py` |
| [156 The customer's own page](156-the-customers-own-page.md) | Built | `tests/test_customer_page.py` |
| [157 Ask StallBreaker](157-ask-stallbreaker.md) | Built | `tests/test_ask.py` |

Status moves Proposed → Agreed (both of us have read it) → In progress (owner named) → Built
(every acceptance check has a passing test, or a manual check written down in the spec).
A spec we decided not to build says Not planned, with the reason at the top.

## Words used in every spec

| Word | Meaning |
|---|---|
| Repair order (RO) | One job on one car, for example `RO-1013` water pump replacement. |
| Promise time | When the customer was told the car would be ready. Missing it is the worst outcome. |
| Bay | A lift or flat bay. A car that has been taken apart cannot leave its bay. |
| Stall | A job that cannot go on because a part is missing. |
| Source | Where a part can come from: a sister store, the local vendor, or the OEM depot. |
| Shortage risk | Share of the 51 real past months in which a lending store's demand was more than it would have left. Above 30% the store is unsafe to borrow from. |
| Plan | Start time, technician and bay for every job, plus where each missing part comes from. |
| Proposal | The plan options offered for one stall, saved until approved, dismissed or replaced. |
| Plan version | A counter that goes up each time a plan is approved. A proposal made on an older version cannot be approved. |
| Minutes | All times are minutes after 08:00. 150 is 10:30. |

## Template

Copy [000-template.md](000-template.md) for a new spec. Keep it short: rules a reviewer can
check, not an essay.
