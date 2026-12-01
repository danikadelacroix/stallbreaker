# 117 Each visitor's own demo day

**Status:** Built · **Owner:** danikadelacroix · **Depends on:** 002, 116 · **Code:** `backend/days.py`, `backend/app.py`, `frontend/src/api.ts`

## Why

On the hosted copy every visitor shared one demo day, kept on the server's temporary disk. Two people
clicking at once changed each other's day, a server restart reset it, and two tabs could land on
different server copies and see different days. With three role views open at once, that showed.

## Rules

**One day per visitor**

1. Each browser gets its own demo day, named by a random id kept in that browser. Every tab and role view in that browser uses the same day; another browser gets a different one.
2. The id is random and says nothing about the person. The day holds only the simulated shop.
3. Reset day resets only that visitor's day.
4. A request without an id uses the one shared day, as before, so local runs, tests and scripts are unchanged. An id that is not 16 to 64 lower-case hex characters is refused.

**Surviving restarts and server copies**

5. Every change to a day gives it a new version number, and that version is saved to private storage under its own name. A saved version is never overwritten, so a cached copy can never be stale.
6. Every response says the day's version. The browser keeps the highest version it has seen, shared by all its tabs, and sends it with each request.
7. A worker loads at least the browser's revision and checks private storage for newer revisions before answering. Each immutable snapshot is created at the next revision's pathname. A competing write receives HTTP 409 and can refresh before the user retries.
8. A successful change has been stored. If publishing fails, discard the local changes and return an error. A hosted worker with no configured store returns HTTP 503.
9. On a laptop without configured storage, days live in local files. A worker that cannot load the revision requested by the browser returns HTTP 409.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3: two ids have separate days; a stall in one is not in the other; a reset in one leaves the other alone | `test_two_visitors_have_separate_days` |
| A2 | Rule 4: no id uses the shared day; a bad id is refused | `test_no_id_uses_the_shared_day_and_a_bad_id_is_refused` |
| A3 | Rules 5, 6: a change raises the version in the response; a read does not, and saves nothing | `test_a_change_raises_the_version_and_a_read_does_not` |
| A4 | Rule 7: a fresh server copy with no local files loads the day from storage | `test_a_fresh_server_copy_loads_the_day_from_storage` |
| A5 | Rule 7: a server copy behind the browser's version loads the newer one | `test_a_server_copy_that_is_behind_catches_up` |
| A6 | A worker that loses a concurrent write restores its last saved state and loads the winner on its next read | `test_storage_conflict_restores_local_state_and_next_read_loads_winner` |
| A7 | After a storage error, warm and fresh workers read the last published revision | `test_failed_storage_write_leaves_warm_and_cold_workers_at_last_saved_revision` |
| M1 | On the hosted copy, two browsers have separate days, and three tabs in one browser agree | manual |

## Where it stands

The automated storage checks use a stand-in. The hosted results below cover the original Spec 117 implementation. Locally in Chrome: two browser profiles got different ids and
separate days, a technician's report reached the same browser's manager tab but not the other browser, a
reset in one left the other alone, and the browser kept the version. A new server copy builds one seeded
template (about 3 s) and copies it for each new visitor (about 5 ms). On the hosted copy, a private Vercel Blob store is connected to the project (`BLOB_READ_WRITE_TOKEN`).
Checked there on 29 Nov 2026 (M1): one day was changed three times (version 3, clock 11:00, the RO-1013
stall open) while another visitor's day stayed at 10:30 with no stall, and a bad id was refused. The same
commit was then redeployed, so every server copy started with an empty disk; reading the day with version
3 brought back the 11:00 clock and the open stall in under a second. The two-browser check also passed
on the hosted copy.

Spec 121 repeated the hosted reset check in three role tabs and a separate browser profile. The three tabs read the new saved revision after reload, and the separate profile kept its original day. The full Spec 121 rehearsal was checked locally against the real API. See [the jury rehearsal](../../README.md#three-tab-jury-rehearsal).

## Out of scope

Sharing a day across devices with a link. Deleting old saved versions (each is about 30 KB).
