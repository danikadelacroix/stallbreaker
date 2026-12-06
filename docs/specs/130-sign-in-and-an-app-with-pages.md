# 130 Sign in, then an app with pages

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 116, 119, 122, 123, 129 · **Code:** `frontend/src/SignIn.tsx`, `frontend/src/session.ts`, `frontend/src/router.tsx`, `frontend/src/roles/Shell.tsx`, `frontend/src/OrdersTable.tsx`, `frontend/src/ActivityPage.tsx`

## Why

A person opening StallBreaker met a marketing page, then a role picker, then one long screen per
role with a switch between roles. That is how a walkthrough is laid out. A product opens on
sign-in, and then gives the person who signed in their own pages, with the shop, the alerts and
their name always in the same place.

## Rules

**Signing in**

1. `/` is the sign-in page: the name, "Sign in to Main Street", one line saying there is no account
   to make, and the people to sign in as, each with their name and job: the service manager, a
   technician (Pooja Rao first; the other technicians are one step away) and the parts counter. On
   a wide screen a picture of the service manager's screen sits beside it.
2. Picking a person signs this browser in as them and opens their first page. The choice is
   remembered on this browser. There is no password box, because there are no accounts; the page
   carries the demo tag. Signing in chooses whose screens are shown. It is not access control on
   the API (as 116 rule 2 said of roles). Since 138 every request carries it and the server
   decides from it what a person is sent and may do; it is still picked, not proven.
3. Signed in, `/` opens the person's first page. Signed out, any app address opens the sign-in
   page. An address for a page the person does not have opens their first page.
4. Old addresses keep working: `/demo` opens sign-in, and `/demo/manager`, `/demo/technician` and
   `/demo/parts` sign in as that role's person. A link from another device (123) opens sign-in on
   the shared day.

**The frame**

5. Every signed-in page has the same frame: a sidebar with the name, the shop and this person's
   pages, and a top bar with the page's name, the demo tag with the shop's clock, a bell, the theme
   switch and the person signed in.
6. The pages. Service manager: Schedule (first), Repair orders, Activity. Technician: My jobs.
   Parts counter: Parts on order (first), Parts check. The sidebar marks the page that is open and
   shows a count on the page where something waits on the person. Later specs add pages: Today,
   now the service manager's first page (132), Stock for the parts counter (133), and Customers
   (135) and Technicians (136) for the service manager, between Repair orders and Activity.
7. Moving between pages does not reload the app, and the frame does not flicker.
8. The bell shows how many things wait on the person and lists them. Picking one opens the page
   where it is done. Since 134 the bell counts what the person has not seen yet and lists what
   happened, with what waits as its first line.
9. The person's menu shows their name and job, switches to another person in one step, and signs
   out.
10. The demo tag opens a small menu: that the shop and its data are simulated, "Use another
    device" (123) and, for the service manager, the clock and "Reset day".
11. On a phone (under 760 px) the pages are a bar along the bottom, left out when the person has
    one page. A person with more than five pages gets the first four and "More", which opens the
    rest (135). The top bar keeps the demo tag, the bell and the person; under 430 px the tag drops
    the clock, which stays in its menu. Nothing scrolls sideways except the board and tables
    inside their own cards. On a laptop the board fits beside the sidebar and the panel without a
    sideways scroll from 1280 px up.

**The pages**

12. Schedule is the service manager's screen of 119 without the log: what waits on them, the
    decision, the board.
13. Repair orders lists every order of the day in a table: order, customer, vehicle, job,
    technician, bay, time, promise and status. Tabs filter by status and show a count each. A
    search box filters by order number, customer, vehicle or job. Picking a row opens the job's
    details, the same panel as on the board.
14. Activity is the day's log, newest first: the morning plan and every decision, each with its time.
15. My jobs is the technician's screen of 116 rules 4 to 8. Who the technician is comes from
    signing in. Parts on order and Parts check are the two halves of the parts counter's screen of
    116 rules 9 to 11.
16. What waits on the person stays beside the work on their first page, as in 122 rule 4.

**The stalled job's tracker**

17. The strip of 122 rule 9 becomes a tracker for the stalled job. It shows only while a job is
    stalled, on each person's first page: the order and the part, four steps (Report, Approve
    plan, Part arrives, Back to work) and one sentence on where it stands. It says "Your turn"
    to the person whose step it is. A technician sees it only for their own job. It has no link
    to another role's screen and gives no instruction for another role.

## What this replaces

- Spec 128, the front page, entirely. Spec 115's landing page rules with it; its theme rules stay.
- Spec 116 rule 1 (the role picker and the role switch in the header) and the picking in rule 4.
- Spec 122 rules 1 to 3 (the rail of roles), the link in rule 9, the "nothing is stalled" strip of
  rule 10, and the layout of rules 13 and 14. What waits on whom (rules 5 to 8, 11, 12) is unchanged.
- Spec 119 rule 12: the log is its own page.

## Acceptance checks

| # | Check | How |
|---|---|---|
| M1 | Rules 1, 2: the sign-in page at 1280 px and 375 px, in both themes; picking each person opens their first page | manual, screenshots |
| M2 | Rules 3, 4: signed out, an app address opens sign-in; the old `/demo` addresses work; a shared-day link joins the day | manual |
| M3 | Rules 5, 6, 7: the frame on every page of every person; the counts; moving between pages without a reload | manual |
| M4 | Rules 8, 9, 10: the bell, the person's menu, the demo menu with the clock and reset | manual |
| M5 | Rule 11: every page at 375 px, no sideways scroll | manual |
| M6 | Rule 13: the tabs' counts add up to 40; search by customer finds the order; a row opens the details | manual |
| M7 | Rule 17: a report as Pooja, the decision as Leela, the order as Jaya: the tracker moves through its steps on each first page and is gone when nothing is stalled | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane, with a model reading notes. M1: the
sign-in page at 1440 px in dark, 1280 px in light and 375 px in dark; each of the three people
opens their first page. M2: signed out, `/app/schedule` opens sign-in; `/demo/manager` signs in and
opens Schedule; the service manager asking for `/app/parts` gets Schedule; a `/#join=` link opens
sign-in with the notice that a shared day was joined. M3: Schedule, Repair orders and Activity as
Leela Nair, My jobs as Pooja Rao, Parts on order and Parts check as Jaya Bose, moving between them
without a reload; the count sits at the end of the sidebar row, and on the icon when the sidebar is
collapsed. M4: the bell (empty and with one item), the person's menu (switching and signing out),
the demo menu with the clock, "Reset day" and "Use another device". M5: sign-in and all six
pages at 375 px with no sideways scroll; the orders table and the parts check scroll inside their
cards. M6: 6 + 0 + 21 + 13 = 40;
"sofia" finds RO-1013; the row opens the job's details. M7: reported as Pooja, approved as Leela
(Local vendor, 11:30), marked here as Jaya; the tracker moved a step each time and then moved on
to the next job short of a part, RO-1007. B1: `npm run build` passes.

Two things found on the way and fixed: a board bar that misses its promise had lost its text to a
style meant for the "part is late" box, and messages now clear when the page changes.

## Out of scope

Accounts, passwords and the API checking who is asking: any screen's action is still accepted
from any browser. A dashboard, a stock page and a customers page come next, each with its own spec.
