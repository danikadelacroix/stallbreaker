# 117 Each visitor's own demo day

**Status:** Built, storage not yet set up on the hosted copy · **Owner:** danikadelacroix · **Depends on:** 002, 116 · **Code:** `backend/days.py`, `backend/app.py`, `frontend/src/api.ts`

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
7. A server copy that is behind the version the browser sends, or has no copy of the day, loads that version from storage before answering. One that is up to date answers without touching storage, so reading costs nothing.
8. Without storage set up (a laptop), days live in local files and nothing else changes.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rules 1, 3: two ids have separate days; a stall in one is not in the other; a reset in one leaves the other alone | `test_two_visitors_have_separate_days` |
| A2 | Rule 4: no id uses the shared day; a bad id is refused | `test_no_id_uses_the_shared_day_and_a_bad_id_is_refused` |
| A3 | Rules 5, 6: a change raises the version in the response; a read does not, and saves nothing | `test_a_change_raises_the_version_and_a_read_does_not` |
| A4 | Rule 7: a fresh server copy with no local files loads the day from storage | `test_a_fresh_server_copy_loads_the_day_from_storage` |
| A5 | Rule 7: a server copy behind the browser's version loads the newer one | `test_a_server_copy_that_is_behind_catches_up` |
| M1 | On the hosted copy, two browsers have separate days, and three tabs in one browser agree | manual |

## Where it stands

A1 to A5 pass, with a stand-in for storage. Locally in Chrome: two browser profiles got different ids and
separate days, a technician's report reached the same browser's manager tab but not the other browser, a
reset in one left the other alone, and the browser kept the version. A new server copy builds one seeded
template (about 3 s) and copies it for each new visitor (about 5 ms). On the hosted copy, storage needs a
private Vercel Blob store connected to the project (`BLOB_READ_WRITE_TOKEN`); without it each server copy
keeps visitors' days on its own disk, which still separates visitors but not server copies. M1 is checked
once the store exists.

## Out of scope

Sharing a day across devices with a link. Deleting old saved versions (each is about 30 KB). Two
writes to the same day at the same moment from two server copies: the later one may be lost; one
person clicking does not do that.
