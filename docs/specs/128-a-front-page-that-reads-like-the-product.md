# 128 A front page that shows the product instead of explaining it

**Status:** Replaced by 130 (sign-in is the front door) · **Owner:** danikadelacroix · **Depends on:** 115, 116, 118, 122, 123 · **Code:** `frontend/src/Landing.tsx`, `frontend/src/landing.css`, `frontend/src/roles/RolePicker.tsx`

## Why

On 5 December the front page was read as a slide deck, not a product: numbered sections, long
paragraphs, a problem statement and a band of numbers before anything to use. A first redo added a
roles section, a table of who can do what, six feature cards and a list of safeguards. That still
read as a presentation: it explained the product in words instead of showing it, and the roles are
already shown on the demo's first screen.

A product's front page shows the product. Pictures of its screens carry the story, and the words are
a heading and a line.

## Rules

**The front page**

1. The page has four parts and nothing else: the header, a first screen, how it works, and get
   started, then the footer. No roles section, no table of who can do what, no feature cards, no
   list of safeguards, no closing band. The footer has the name, one line, the links into the demo shop, and a note that
   the data is simulated: no links to source code or specs, and no word on where it was built.
2. The first screen has a heading, one sentence, and one button, "Open the demo shop", next to a
   picture of the service manager's screen: the stall waiting for a decision, the recommended plan,
   and the board with the stalled job moved.
3. How it works is three pictures of real screens side by side, in the order the work happens: the
   technician reporting the part by voice, the service manager comparing the sources and approving a
   plan, and the parts counter following the part in. Each picture has a title of a few words and at
   most one short line under it.
4. Get started gives three short steps (open the demo shop, choose your role, bring a teammate in on
   another device) and the button.
5. Every picture is a link into the demo, so whatever looks like a button in it opens the demo: the
   first-screen picture opens the role picker, and each how-it-works picture opens that role's screen. The words and numbers in the pictures are the demo day's own for RO-1013 at 10:30.
6. No block of text on the page is longer than one sentence, except the get-started steps.

**The role picker**

7. The role picker shows the heading, its one line and the three role cards. The paragraph under the
   cards goes: the numbered cards already give the order of the work, and the front page already says
   there is no account to make.

**What stays from earlier specs**

8. Spec 115 rules 4 and 6 to 13 still hold: every number comes from the demo day, nothing claims a
   customer, an integration or a result that does not exist, both themes work, no gradients, glows,
   blue or purple, safety orange is the one signal colour, times are monospaced, and the page works
   from 375 px wide with no sideways scroll. This spec replaces spec 115 rules 2, 3, 5 and 14, the
   last sentence of spec 116 rule 2, and the role picker's part of spec 118 rules 8 and 10.
9. No sign-in or sign-up form, and no customer logos, quotes or ratings, because there are none.

## Acceptance checks

| # | Check | How |
|---|---|---|
| M1 | Rules 1, 2, 6: the page at 1280 px and at 375 px, in both themes | manual, screenshots |
| M2 | Rules 3, 5: the three pictures in order; each opens the demo at its screen | manual |
| M3 | Rule 7: the role picker has no paragraph under the cards | manual |
| M4 | Rule 8: no sideways scroll at 375 px; no blue, purple or gradient in `landing.css` | manual, a grep |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 5 Dec 2026, locally in Chrome. M1: the page at 1280 px in light and at 375 px in dark; at
phone width the first-screen picture shows the decision and the board, without the plan card. M2: the
three pictures in order, each linking to its role's screen, none cut off. M3: the role picker has no
paragraph under the cards. M4: no sideways scroll at 375 px, and `landing.css` has no blue, purple or
gradient. The numbers in the pictures were read from the API for RO-1013 at 10:30.

## Out of scope

A sign-in page. Real sign-in needs accounts for each shop, roles given out by the service manager,
and the API checking a person's role on every action; today any screen's action is accepted from any
browser. The three role screens get the same treatment next, one at a time.
