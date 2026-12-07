# 149 The front door

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 130, 138, 144 · **Code:** `frontend/src/SignIn.tsx`, `frontend/src/roles/Shell.tsx`, `frontend/src/signin.css`

## Why

Signing in is picking a person. That is enough for a shop that is simulated, and it is said in
the README. What was wrong was around it. The first screen never said what kind of business
the product is for. It said three times that it was not real. Every person's own menu offered
"Switch to: Service manager". "Switch shop" signed the person out and left the same shop
chosen, and with the second shop chosen the picture still named the first shop's manager.

## Rules

1. The first screen says who the product is for in one sentence, under the headline and, on a
   small screen where the headline is not shown, on the sign-in card.
2. The first screen says once that it is a demo: one line under the people, which also says
   that in a dealership this is the dealer's own sign-in. The "Demo environment" tag and "No
   account needed" are gone from it.
3. Seeing the day as another person is a thing only a demo has. It is in the Demo menu, under
   "See the day as", for every role. A person's own menu holds their name, the other shops and
   "Sign out".
4. "Go to" another shop signs the person out and opens the sign-in with that shop already
   chosen, since each shop has its own people (144). A shop with no other shop shows no such
   line.
5. The picture on the first screen names no person.

This changes 130 rule 9, which put the switch between people in the person's menu.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| M1 | Rules 1, 2, 5 on the first screen at desktop width and at 375 px | manual |
| M2 | Rule 3: the Demo menu lists the two other people of the shop; the person's menu does not | manual |
| M3 | Rule 4: "Go to Lakeside" from Main Street opens "Sign in to Lakeside" with Lakeside's people | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 7 Dec 2026, locally in the app's browser pane. M1 to M3 pass: signed in as Main
Street's service manager, the person's menu read "Go to Lakeside" and "Sign out", the Demo
menu listed Pooja Rao and Jaya Bose under "See the day as", and "Go to Lakeside" opened "Sign
in to Lakeside" with Farah Khan, Asha Kapoor and Mitali Sen.

Not done: nothing proves who a person is. The server decides what each role may see and do
(138); a real sign-in plugs in at `backend/who.py`.
