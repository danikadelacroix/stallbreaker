# 124 The reader knows who is speaking

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 112, 116, 120, 121 · **Code:** `backend/intake.py`, `frontend/src/IntakePanel.tsx`

## Why

A technician at a car says "no gasket kit on mine", not "RO-1013 has no gasket kit". The
technician's screen knows who is using it (116), but the reader was never told. Two things went
wrong because of that on the demo day:

- "no gasket kit in the bin", typed by Pooja, could not be read at all: it names no job.
- "the explorer im on, gskt kit in the bin is for the 2.0 not the 2.5", typed by Pooja, was read
  by the model as the day's other Explorer (RO-1007, Meera's). That job is open and has a kit, so
  every check passed and only the confirm card stood in the way (found by hand, 3 Dec 2026).

## Rules

**Who is speaking**

1. The technician's screen sends the technician chosen on it with every note, typed or spoken. The service manager's and the parts counter's screens send nobody: they pass on what someone else said.
2. A speaker who is not a technician of the day is refused (422).

**What a speaker changes**

3. Words in the first person ("I", "me", "my car", "mine", "the one I'm on") mean one of the speaker's own open repair orders.
4. A note that names no job at all (no number, vehicle, bay or technician) is about one of the speaker's own open repair orders.
5. When several open jobs fit a note equally, the speaker's own is meant.
6. What the note says still comes first: a repair order number, or another technician's name, means that job, whoever is speaking.
7. With no speaker, every note is read exactly as before. The request sent to a model is the same, byte for byte, so the published score on the outside notes (121) still stands.

**The model**

8. With a speaker, the model is also told who wrote the note and which open repair orders are theirs, and what rules 3 to 6 say.
9. A model's reading of a first-person note must be one of the speaker's own repair orders, unless the note names a repair order number or that job's technician. One that is not is thrown away and the rules read the note (112 rules 7, 10).

**The confirm card**

10. When a reading is for a job that is not the speaker's own, the confirm card says whose job it is, before the technician confirms.

## API

| Method | Path | Change |
|---|---|---|
| POST | `/api/intake` | Body gains `speaker`, a technician's id, or nothing. The reading gains `technician`, whose job it is. |

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 3, 4: "no gasket kit in the bin" and "the one im on has no tensioner" are read to the speaker's job, and are unclear or about another job without a speaker | `test_a_first_person_note_means_the_speakers_job` |
| A2 | Rule 5: when two jobs fit, the speaker's is chosen | `test_a_tie_goes_to_the_speakers_job` |
| A3 | Rule 6: a number or another technician's name wins over the speaker | `test_what_the_note_names_wins_over_the_speaker` |
| A4 | Rules 2, 7: an unknown speaker is refused; with no speaker the model's request is unchanged | `test_no_speaker_changes_nothing_and_a_stranger_is_refused` |
| A5 | Rules 8, 9: the model is told who wrote the note; a first-person reading for someone else's job is thrown away and the rules read it | `test_a_model_cannot_read_my_car_as_someone_elses` |
| A6 | Rule 10 and the API: a reading says whose job it is | `test_a_reading_says_whose_job_it_is` |
| A7 | The test notes with a speaker are read right by the rules | `test_the_published_score_matches_the_rules_reader` (extended) |
| A8 | Rules 1, 10 in a browser, and the real model on the note that went wrong | manual check, below |

## Manual check (3 Dec 2026, local, real model: `openai/gpt-oss-120b` on Groq)

- Five notes sent with a speaker, read through the app: "the explorer im on, gskt kit in the bin is for
  the 2.0 not the 2.5" and "no gasket kit in the bin" as Pooja gave RO-1013's gasket kit; "the one im on
  has no tensioner" as Meera gave RO-1007's tensioner; "1007 has no tensioner" as Pooja gave RO-1007; "my
  car has no battery" as Pooja came out unclear. All five right; the model read the first four itself.
- In the browser as Pooja, the first of those notes came out as RO-1013's gasket kit again, but this
  time the model answered "unclear" and the rules read it, which the card said. The model does not give
  the same answer every time; both paths now end at the right job.
- In the browser as Pooja, "1007 has no tensioner" showed "This is Meera's job, not yours. Check it is
  the one you mean before sending." above the buttons.

## Out of scope

Working out who is speaking from the voice. A speaker for the manager or the parts counter.
Scoring a model on notes with a speaker on a frozen set: the outside notes have none, and new
ones written by us would flatter us.
