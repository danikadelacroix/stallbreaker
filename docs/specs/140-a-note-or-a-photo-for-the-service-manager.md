# 140 A note or a photo for the service manager

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 116, 121, 125, 138 · **Code:** `backend/photos.py`, `backend/notices.py`, `backend/llm.py`, `frontend/src/Photos.tsx`, `frontend/src/IntakePanel.tsx`

## Why

A technician could tell the shop one thing: a part is missing. Anything else typed or said into
the note box ended as "Could not read this note", with nowhere to send it. And a wrong part in
the bin is easier to show than to describe: the phone in the technician's hand has a camera, and
the app had no use for it.

## Rules

**A note**

1. A technician can send the service manager a note in their own words, up to 600 characters.
   Nothing is read into it: it arrives as written. The note box offers this when a note could
   not be read as a part report.
2. A note that can only mean one open repair order (it names the number, or the technician has
   one job it fits) is filed with that job. Otherwise it has no job.
3. The service manager finds each note under "Waiting on you", with who sent it and the job, and
   marks it "Seen". Only the service manager can mark it.
4. The log keeps each note with who sent it. The Activity page lists it and the service
   manager's bell hears it.

**A photo**

5. The technician on a job can add a photo to it, taken with the phone's camera or chosen from
   its files. The browser shrinks it first: longest side 1280 px, JPEG, at most 300 KB.
6. The server takes only a JPEG of at most 300 KB (422 otherwise) and at most three photos for
   one job (409 for a fourth).
7. A job's photos show on the technician's job, in the job's drawer for the service manager and
   the parts counter, and on the service manager's decision card for that job. A photo opens
   full size when tapped.
8. A photo is sent to the service manager, the parts counter and the technician on that job, and
   to nobody else (403).
9. Photos are kept in the day's own file. They go when the day is reset.
10. The log keeps each photo with who added it, and the service manager's bell hears it.

**Reading a photo**

11. With a vision model set up (`LLM_VISION_MODEL`, next to the provider and key of spec 121), a
    photo offers "Read the label". The model is sent that photo with the job and the parts that
    job needs, and asked what the label says and which of those parts it shows.
12. Code checks the answer: the part is one this job needs and is not already on its way. A
    reading that passes is put to the person as "Is this right?" with the label's words beside
    the photo. "Yes" reports that part missing as before (spec 116). The reading itself reports
    nothing.
13. A reading that fails the check, a model that is not sure and a call that fails all say
    "Could not read this photo" and change nothing.
14. A photo leaves the shop only when a person taps "Read the label", and the button says that
    an AI service reads it. With no vision model there is no such button.

## API

- `POST /api/notes` with `{text}`: a technician only. Answers `{notice_id, ro_id}`.
- `POST /api/photos` with `{ro_id, image}` (the JPEG as base64): the technician on the job only.
  Answers `{day}`.
- `GET /api/photos/{id}` answers the JPEG.
- `POST /api/photos/{id}/read` answers a reading in the shape of `/api/intake`: kind
  `missing_part` or `unclear`. Saves nothing. 409 when no vision model is set up.
- Each order in the day gains `photos`: `[{id, at_min, by}]`. `/api/intake/info` gains
  `reads_photos`.
- A notice of kind `note`. The log gains `note_sent` with `{ro_id, technician, by, text}` and
  `photo_added` with `{ro_id, technician, by, photo_id}`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3, 4: a technician's note waits on the service manager with their name, the log names them, and only the service manager marks it seen | `test_a_note_reaches_the_service_manager` |
| A2 | Rule 2: a note naming a repair order is filed with it; a note that fits no single job has none | `test_a_note_is_filed_with_the_job_it_names` |
| A3 | Rule 1: the service manager and the parts counter cannot send a note; an empty or over-long note is refused | `test_only_a_technician_sends_a_note` |
| A4 | Rules 5, 7, 10: a photo added by the job's technician is on that job for all three roles, is served back byte for byte, and is in the log | `test_a_photo_is_kept_with_its_job` |
| A5 | Rule 6: not a JPEG, too large, a fourth photo and an unknown job are each refused and nothing is kept | `test_a_photo_must_be_a_small_jpeg` |
| A6 | Rules 5, 8: another technician can neither add a photo to the job nor be sent one | `test_a_photo_is_for_the_people_on_the_job` |
| A7 | Rule 9: a reset day has no photos | `test_photos_go_with_the_day` |
| A8 | Rules 11, 12: a stand-in model's answer naming a part of the job comes back as a reading to confirm, and nothing is reported | `test_a_photo_reading_is_put_to_a_person` |
| A9 | Rules 12, 13, 14: a part the job does not need, a part already reported, an unsure model and a failed call are each "could not read"; with no vision model the reading is refused and `reads_photos` is false | `test_a_photo_reading_is_checked` |
| M1 | Rules 1, 3, 5, 7: as Pooja at 375 px send a note and add a photo to RO-1013; as the service manager see both and open the photo | manual |
| B1 | The frontend builds | `npm run build` in CI |

## Where it stands

Checked on 6 Dec 2026, locally in the app's browser pane. A1 to A9 pass. M1, at 375 px as Pooja:
a picture of 2400 by 1600 px picked on RO-1013 came back as a 1280 px JPEG under 300 KB, shows
as a small picture on the job and opens full size with "RO-1013 · added 10:30 by Pooja Rao".
"Customer asked us to look at the wipers too" came back as "Could not read this note" with
"Send to the service manager", and after the tap "Sent to the service manager, with RO-1013".
As the service manager: the note waits as "Note from a technician · Pooja Rao · RO-1013" with
"Seen" and goes once tapped; the photo is on the decision card for RO-1013 and in the job's
drawer; the bell and the Activity page list the note and the photo.

Rules 11 to 14 were tried once against a real vision model (`qwen/qwen3.8-27b` on Groq) with a
made-up label: "Read the label · AI" answered in about a second with "Water pump gasket kit is
missing or wrong" and the label's words, and "Yes" reported the part. Not checked: a photo from
a real phone camera, a real part label, the parts counter's drawer, the dark theme, and the
live site, where the vision model is not set yet.

On the live site, 6 Dec 2026, after the push: Pooja added a 1600 px picture to RO-1013 and it
showed on her job; the service manager's decision card showed it under "From the technician".
No "Read the label" button is offered there, as no vision model is set on the host.

On the live site, 6 Dec 2026, after a vision model was set on the host: the page offers "Read
the label", but reading a drawn label of the water pump gasket kit on RO-1013 came back "The
photo could not be read just now." The AI service answered 404 because the model name set on
the host ends in two stray characters. Nothing was reported. Reading a label on the live site
is not working until that setting is corrected.

The setting was corrected the same night. The same drawn label was then read by the vision
model in 1.2 seconds as the water pump gasket kit on RO-1013, quoting the label's words, for
Pooja to confirm. Still not checked: a photo of a real part label from a phone camera.

## Out of scope

A reply from the service manager to a note. Notes from the parts counter. Photos added by anyone
but the job's technician. Removing a photo. Checking in code that the label's words are really in
the picture: they are the model's reading, shown beside the photo for the person to compare.
