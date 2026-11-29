# 120 Voice that works: spoken numbers and a spoken read-back

**Status:** Built; a real voice still to try (M2) · **Owner:** danikadelacroix · **Depends on:** 112, 114, 116 · **Changes:** 112 (how a repair order is found), 116 (rule 13) · **Code:** `backend/intake.py`, `frontend/src/IntakePanel.tsx`, `frontend/src/useReadBack.ts`

## Why

The note box has a Speak button (116), but a note that is spoken does not arrive the way it is typed.
A technician says "ten thirteen", and the speech engine may write "1013", "10 13", "10:13" or "ten
thirteen". The reader only understood the first. On ten likely transcripts of "1013 no gasket kit" it
read five. And a technician with both hands on a car cannot read a confirm card: the app should say
what it understood.

## Rules

**Spoken job numbers**

1. A repair order may be named by number words or split digits: "ten thirteen", "ten oh seven", "one zero one three", "one thousand thirteen", "10 13". They are read as the number only when that number is an open repair order today.
2. A clock-like "10:13" is read as repair order 1013 only when no order is named any other way, it is an open repair order, and nothing marks it as a time (at, by, till, until, around, before, after, am, pm). A time stays a time: "won't be here till 12:30" and "the customer is coming at ten thirty" name no order.
3. Bays may be spoken too: "bay seven" is Bay 7.
4. Nothing else about finding the order changes: a typed number, the vehicle, the bay and the technician work as in 112, and the same checks apply to every reading (112 rule 7).

**Misheard parts**

5. A few part names are written wrongly by speech engines in a predictable way: "break pads" and "break fluid" (brake), "gas kit" (gasket kit), "routers" (rotors). These are read as the part, only for a job that needs that part. The list is short on purpose and grows only from transcripts someone has actually seen.

**Spoken read-back**

6. A spoken note is read as soon as the person stops speaking, with no second button. The app then says aloud what it understood, in the words on the confirm card: the repair order digit by digit, the job, the part and what happened, then "Is that right?". An unclear note is answered aloud with the reason.
7. Reading aloud uses the browser's own speech; no audio leaves through the app. It happens only for notes that were spoken, never for typed ones, and a switch next to the Speak button turns it off (remembered on that browser). Where the browser cannot speak, nothing changes.
8. The person still confirms with the button. Saying "yes" does not confirm.

**The test set**

9. Spoken forms go into `dev` and `held_out`. The `outside` notes are not changed, and their score is published again whatever it is.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3: number words, split digits, "one thousand thirteen" and "bay seven" find the order | `test_a_spoken_job_number_is_read` |
| A2 | Rule 2: "10:13" is the order when nothing else names one; a time after "till" or "at" is not | `test_a_time_is_not_taken_for_a_job_number` |
| A3 | Rule 5: the listed mishearings are read as the part, and only for a job that needs it | `test_common_mishearings_of_parts_are_read` |
| A4 | Rule 9: the score file matches a fresh run; the outside group still has its 40 notes | `test_the_published_score_matches_the_rules_reader` |
| M1 | Rules 6, 7: a spoken note is read back with the order digit by digit; a typed one is not; the switch turns it off and stays off | manual, browser (speech calls recorded) |
| M2 | A real voice in Chrome: "ten thirteen, no gasket kit" reaches the confirm card | manual, by a person |

## Where it stands

A1 to A4 pass. The ten likely transcripts of "1013 no gasket kit" that scored 5 now score 10. On the test
set the rules read 32 of 32 tuning notes and 30 of 30 held-out notes, both including the new spoken forms,
which were written alongside the rules and so say little; the outside score did not move (32 of 40, the
same misses by kind). M1 was checked in Chrome with a stand-in microphone and speaker: "ten thirteen no
gasket kit" was read without a second button and answered "R O 1 0 1 3, Water pump replacement. Water
pump gasket kit is missing or wrong. Is that right?"; a typed note was not read aloud; an unclear note
was answered with its reason; the switch turned read-back off and stayed off after a reload. M2 is open:
feeding synthesized speech into Chrome's microphone reached the note box once with the wrong words and
then heard nothing, so only a person's voice can settle how well the browser's speech engine hears a
workshop.

## Out of scope

Spoken clock times ("till twelve thirty"); speech engines write times as digits. Confirming by voice.
Languages other than English. Our own speech models: the browser's are used.
