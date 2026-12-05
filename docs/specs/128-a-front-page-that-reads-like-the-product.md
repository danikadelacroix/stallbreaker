# 128 A front page that reads like the product

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 115, 116, 122, 123 · **Code:** `frontend/src/Landing.tsx`, `frontend/src/landing.css`

## Why

On 5 December the front page was read as a slide deck, not a product someone would sign their shop
up for: numbered section labels, long paragraphs, a problem statement and a band of numbers before
anything to use, and three roles described in prose with no word on what each may do.

Product sites for dealerships and repair shops open differently. They say what the product is and
who uses it, show the product itself, give each person on the team their own part of the page, show
who can do what, and offer one clear way in. This spec makes the front page work that way, using
only what StallBreaker does today.

## Rules

**The first screen**

1. The first screen says what StallBreaker is and who uses it in one heading and one sentence, shows
   the product itself (the service manager's screen with the decision waiting and the board with the
   stalled job moved), and has one main button, "Open the demo shop". A second button goes to how it
   works.
2. No numbered section labels anywhere, and no block of body text longer than two sentences.

**What it does**

3. A product section shows six parts of one workspace, each in a sentence or two: reading a
   technician's note, comparing every source, re-planning the day, following up on ordered parts,
   drafting the customer's new time, and the decision log.

**Roles and what each may do**

4. A roles section has one tab per role. Each tab gives the role's job, a picture of what their
   screen shows, what they can do, what is not theirs, and a button that opens the demo as that role.
   The "can" and "not theirs" lists come from `roleInfo.ts`, the same lists the role screens use.
5. A table shows which role can do each main action, as each role's screen allows today:

   | Action | Technician | Service manager | Parts counter |
   |---|---|---|---|
   | See the day | Their own jobs | Every bay and job | Every ordered part |
   | Report a missing part | Yes | Yes | Yes |
   | Say a part is here | Yes | Yes | Yes |
   | Record what a source said | | Yes | Yes |
   | Order parts ahead, up to $50 | | | Yes |
   | See part costs | | Yes | Yes |
   | Choose a source and approve a plan | | Yes | |
   | Tell a customer their new time | | Yes | |

6. The page says plainly that the demo shop has no sign-in, so anyone can try all three roles, and
   that each screen shows only that role's actions.

**Getting started**

7. A get-started section gives three steps: open the demo shop (Main Street, set up with 10 bays,
   10 technicians and 40 repair orders), choose a role, and bring a teammate in on a phone or a second
   laptop with "Use another device" (spec 123).
8. A section on control says: nothing is ordered or moved until the service manager approves; the app
   never contacts a supplier itself; a note is saved only after the person confirms what was read;
   every decision is logged; each visitor's demo day is their own.

**What stays from 115**

9. Spec 115 rules 4 and 6 to 14 still hold: every number comes from the demo day, nothing claims a
   customer, an integration or a result that does not exist, both themes work, no gradients, glows,
   blue or purple, safety orange is the one signal colour, times are monospaced, and the page works
   from 375 px wide with no sideways scroll. This spec replaces spec 115 rules 2, 3 and 5.
10. No sign-in or sign-up form, and no customer logos, quotes or ratings, because there are none.

## Acceptance checks

| # | Check | How |
|---|---|---|
| M1 | Rules 1, 2: the first screen at 1280 px and at 375 px | manual, screenshots |
| M2 | Rules 4, 5: each tab shows `roleInfo.ts`'s lists, and every "Yes" in the table was checked against that role's screen | manual |
| M3 | Rule 9: both themes; no sideways scroll at 375 px; no blue, purple or gradient in the styles | manual, a grep of `landing.css` |
| M4 | The role picker at `/demo`, which shares the front page's styles, still looks as before | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 5 Dec 2026, locally in Chrome. M1: the first screen at 1280 px (dark and light) and at 375 px.
M2: the three tabs switch by click and by arrow keys and show `roleInfo.ts`'s lists; the table was
checked against `TechnicianView.tsx`, `App.tsx`, `PartsView.tsx` and `OrderPanel.tsx`. M3: no sideways
scroll at 375 px, the table fits without scrolling, and `landing.css` has no blue, purple or gradient.
M4: the role picker at `/demo` looks as before. The plan numbers in the pictures are the demo day's
own for RO-1013 at 10:30, read from the API.

## Out of scope

Real sign-in, and the API checking a person's role: today any screen's action is accepted from any
browser. The role picker and the three role screens get the same treatment next, one at a time.
