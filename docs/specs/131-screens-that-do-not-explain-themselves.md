# 131 Screens that do not explain themselves

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 103, 112, 116, 120, 121, 122, 125, 130 · **Code:** `frontend/src/IntakePanel.tsx`, `frontend/src/StallCard.tsx`, `frontend/src/Inbox.tsx`, `frontend/src/LogPanel.tsx`, `frontend/src/roles/Shell.tsx`

## Why

The screens carried text about how the app works: which model read a note and how it scored on
test notes, who wrote each sentence, what each role is for, and that the data is simulated, in the
header of every page. A person doing their job needs none of it in front of them. What they do
need to know is said once, briefly, where it matters.

## Rules

1. No screen names a model or a provider, gives a test score, or says how something was built.
2. The note box says one thing about where a note goes, and only when it leaves the device:
   "Notes are read by an AI service. Phone numbers, emails and VINs are removed first." When the
   rules on the server read the note, it says nothing.
3. A reading shows what was understood and the words it came from. It does not say who read it,
   and it does not announce that the rules read it because a model could not.
4. A customer message drafted by a model is marked "AI draft" wherever it is shown (the plan, the
   service manager's list, the activity page), so the person sending it knows to read it first. A
   message in fixed wording has no mark. Why a model's draft was not used is not shown.
5. The reason for a plan is shown without saying who wrote it.
6. The demo tag in the top bar is the one place that says the shop and its data are simulated
   (130 rule 10). Page headers do not repeat it.
7. The panel of what waits on a person has no description of the role and no list of what the role
   can and cannot do.
8. The activity page says what the morning plan was, not what built it.
9. The line about speech stays, in one short sentence: the browser's own speech service does the
   listening (116 rule 14).

## What stays

The API is unchanged: `read_by`, `written_by`, `reason_by`, `fell_back_because` and
`/api/intake/info` still say who read or wrote what and why a model was not used, and the log
keeps them. The README keeps the readers, their scores and how the plans are built.

## What this replaces

The on-screen part of: 103 rules 6, 7 and 8; 112 rules 10 and 14; 121's line on the note box;
125 rule 6's "who wrote it"; 122 rule 4's "What this role does".

## Acceptance checks

| # | Check | How |
|---|---|---|
| M1 | Rules 1, 2, 3: the note box on each person's page, with a model reading and with the rules reading | manual |
| M2 | Rules 4, 5: a plan with a customer to tell, on the card, in the list and on the activity page | manual |
| M3 | Rules 6, 7, 8: the top bar, the panel and the activity page | manual |
| M4 | Rule 1: no model name, provider name or score in the built app's text | a grep of `frontend/src` |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally, with a model reading notes. M1: the note box on My jobs and on
Parts on order shows the one line about the AI service and the line about speech, and nothing
else; the box was not checked with the rules reading, which needs the API started without a key.
M2: the customer message for RO-1013 carries "AI draft" on the plan card, in the service
manager's list and on the Activity page after the decision; the reason is shown with no author. M3: the top bar says
"Demo" once, the panel has no role description, and Activity opens with "Morning plan: 40 repair
orders, 0 promises missed." M4: a search of `frontend/src` for model and provider names finds one
comment in `types.ts` and no text shown on a screen. B1: `npm run build` passes.
