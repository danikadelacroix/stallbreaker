# 144 Two shops

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 117, 123, 129, 130, 138 · **Code:** `backend/shops.py`, `backend/seed.py`, `backend/days.py`, `backend/who.py`, `backend/app.py`, `frontend/src/SignIn.tsx`, `frontend/src/api.ts`

## Why

The app held one shop. A dealer group has several, each with its own people, bays, repair orders
and shelf, and nobody at one shop should see or change another shop's day.

## Rules

**Two shops, kept apart**

1. There are two shops: Main Street (10 technicians, 10 bays, 40 repair orders) and Lakeside
   (6 technicians, 6 bays, 24 repair orders). Each has its own service manager, parts counter,
   technicians, customers, repair order numbers, plan and shelf.
2. Each shop's day is its own database. Nothing in one shop's database refers to the other.
3. Every request says which shop it is for. A request that names no shop is for Main Street. A
   shop that does not exist is refused (400).
4. A change in one shop changes nothing in the other: not its orders, its stock, its log, its
   plan, nor what waits on its people.
5. The parts catalogue, the job types, the two sister stores and the two suppliers are the same
   for both shops. Each shop orders from them on its own account.

**Who may ask**

6. A person belongs to one shop. A request for a shop from a person of the other shop is refused
   (403), whatever the role and whatever is asked.
7. The service manager and the parts counter now say who they are, as technicians do. In
   Lakeside a request from a role that names nobody is refused (401). In Main Street it is still
   taken as that shop's own, so nothing that worked before stops working.

**Signing in**

8. Sign-in asks for the shop first, then the person. The shop's name is on every screen. The
   person menu has "Switch shop", which goes back to sign-in.
9. A browser keeps one demo day. Both shops live in it, each saved on its own, so a link that
   shares a day shares both shops, and the other device chooses its shop when it signs in.
10. "Reset day" resets the shop it was pressed in. The other shop keeps its day.

## API

Header `X-Shop: main | lake` on every request. `GET /api/shops` (open to anyone) answers
`[{id, name, technicians, bays, orders}]`. `GET /api/people` answers the people of the shop the
request names. Staff send `X-Person` with their id (`manager`, `parts`, `lake-manager`,
`lake-parts`).

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 5: the two shops hold different people, bays, orders and customers, and the same catalogue | `test_two_shops_hold_different_people_and_orders` |
| A2 | Rules 2, 4: a reported part, a count and a new order in one shop leave everything the other shop is sent unchanged, and the other way round | `test_a_change_in_one_shop_leaves_the_other_alone` |
| A3 | Rule 6: a Main Street technician, service manager and parts counter are each refused in Lakeside on reading, on changing and on the sign-in checks, and Lakeside's people in Main Street | `test_a_person_of_one_shop_is_refused_in_the_other` |
| A4 | Rules 3, 7: no shop named is Main Street; an unknown shop is 400; a nameless role is 401 in Lakeside | `test_which_shop_a_request_is_for` |
| A5 | Rule 10: resetting one shop leaves the other as it was | `test_reset_is_for_one_shop` |
| A6 | Rule 9: in one visitor's day both shops are kept, and their saved versions do not collide in storage | `test_both_shops_live_in_one_visitors_day` |
| A7 | Lakeside's day is sound: nobody and no bay is used twice, every job has the skill and the bay kind it needs, and it has a stall to find | `test_lakesides_day_is_sound` |
| A8 | The seeded Lakeside day that ships with the code equals a fresh seed | `test_the_shipped_lakeside_day_is_a_fresh_seed` |
| A9 | Lakeside's whole stall story works: report, plans, approve, and nobody is booked twice | `test_a_stall_is_planned_in_lakeside` |
| M1 | Rules 8, 9 on screen: sign in to each shop in turn in one browser; a part reported in one does not show in the other | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A9 pass. M1 at 800 px: the
sign-in page shows "Main Street · 10 technicians · 10 bays" and "Lakeside · 6 technicians · 6
bays"; choosing Lakeside lists Farah Khan, Asha Kapoor and Mitali Sen and the page reads "Sign
in to Lakeside". As Asha the page says Lakeside and shows her four jobs (RO-2001, 2007, 2014,
2018). As Farah the Today page reads "24 repair orders today". From the console, a request for
Lakeside as Main Street's Pooja, and one for Main Street as Asha, both answer 403 "You are not
signed in to this shop."

How it is built: the day's slot in storage is the day's id for Main Street, as before, and the
id followed by the shop for Lakeside, so days saved before this spec still open. Who belongs to
which shop is the list in `backend/shops.py`; the check is made before anything is read.

Not checked: the live site, a shared link opened on a second device, the dark theme, 375 px.
An unnamed service manager or parts counter is still accepted in Main Street (rule 7), so that
a browser signed in before this spec keeps working.

On the live site, 6 Dec 2026, after the push: Lakeside opened with 24 orders from RO-2001 and
its six technicians. Pooja asking for Lakeside's day and Lakeside's service manager asking for
Main Street's were both answered 403 "You are not signed in to this shop."; Lakeside with no
person named was 401. A flag sent in Main Street did not appear in Lakeside. A day saved in
this browser before the push still opened as Main Street.

## Out of scope

A view across both shops for the group. Stock moved or borrowed between the two shops: each
orders from the sister stores and suppliers on its own. Adding or renaming a shop in the app.
Proof of who is asking: a person is still who the sign-in screen says, so rule 6 keeps honest
people apart and is the place a real sign-in would plug in.
