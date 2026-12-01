# 123 One day on several devices, and storage read only when needed

**Status:** Built; two real devices on the hosted copy still to try · **Owner:** danikadelacroix · **Depends on:** 116, 117, 122 · **Code:** `backend/days.py`, `backend/app.py`, `frontend/src/api.ts`, `frontend/src/roles/`

## Why

Each browser has its own demo day (117), so the three roles can only be shown by switching tabs
in one browser. In a room, the story is a technician speaking into a phone and the service
manager's laptop showing the report a few seconds later. That needs one day on several devices.

Looking at how to do it showed a cost that is there today. A server copy looks in private
storage for a newer version of the day on every request, and every open role screen sends 30 to
60 requests a minute. The hosting plan includes 10,000 storage reads and 2,000 writes a month,
and stops storage for 30 days if a limit is passed (Vercel's Blob usage and pricing page, read
2 Dec 2026; it does not say whether a read that finds nothing counts, so this spec assumes it
does). A few hours of open screens could switch the hosted demo off. A browser that is not
sharing its day already knows its newest version, so those reads find nothing.

## Rules

**Storage is read only when needed** (this replaces "checks private storage for newer revisions before answering" in 117 rule 7)

1. A server copy reads storage for a day in these cases only: to load the version the browser names, when the copy is behind it; when the copy has no copy of the day at all, or has just lost a write for it, and then it looks for anything newer; and to look for newer versions for a request that says its day is shared (rule 6) or that names no version.
2. Looking for newer versions on behalf of a shared day, or of a request that names no version, happens at most once every 4 seconds for each day on each server copy.
3. A screen refreshing from a browser that does not share its day reads nothing from storage.
4. Who wins a change is still decided by the create-only write of 117: a device that is behind gets a 409, nothing changes, and it sees the newer day on its next refresh.

**One day on several devices**

5. Every role screen and the role picker offer "Use another device": a link and a QR code that open this day in another browser. The link carries the day's id after a `#`, so the id is not part of any request to a server.
6. Opening the link makes that browser use the shared day, takes the id out of the address bar, and shows the role picker. The browser that showed the link and every browser that opened it mark the day as shared and say so with each request (`X-Day-Shared: 1`).
7. A shared day says "Shared day" in the top bar of every device on it. From there a person can leave it and start a day of their own on that device.
8. On a shared day, what one device does shows on the others within about 8 seconds: their own 4-second refresh plus rule 2.
9. The id is the only key to a day. Anyone with the link can change that day and no other. A day holds only the simulated shop.

## API

No new endpoint. A request may carry `X-Day-Shared: 1` next to `X-Demo-Day` and `X-Day-Version`.

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 3: refreshing from one browser, with its version, reads nothing from storage | `test_a_refresh_from_one_browser_reads_nothing_from_storage` |
| A2 | Rules 1, 2: a request for a shared day finds a version saved by another server copy, and looks at most once every 4 seconds | `test_a_shared_day_looks_for_newer_versions_every_few_seconds` |
| A3 | Rules 1, 6, 8: a second device joins on a fresh server copy, sees the day as it is, changes it, and the first device sees the change | `test_a_second_device_joins_and_both_see_each_other` |
| A4 | Rule 4: a device that is behind cannot change the day, and can after its next refresh | `test_a_device_that_is_behind_cannot_change_the_day` |
| A5 | Rule 1: a fresh server copy, and a request that names no version, still reach the newest version | the checks of 117 (A4 to A7 there) still pass |
| A6 | Rules 5 to 7: in two browsers, the link and the QR code join the day, the id leaves the address bar, both say "Shared day", and leaving gives a day of one's own | manual check, below |

## Manual check (2 Dec 2026, local, Chrome)

Two browsers were stood in for by two addresses of the same local site, which keep separate
browser storage. Locally there is one server copy and no private storage, so this checks the
link, the screens and the handoff; rules 1 to 4 are checked by the tests with a stand-in store.

- Device 1, service manager screen: "Use another device" opens a box with a QR code, the link
  (`/demo#join=` and the day's id), "Copy the link" and "Done". The top bar then says "Shared day".
- Device 2, phone width, opening the link: the role picker says "You joined a shared day", the
  address bar shows `/demo` with no id, and the browser now uses device 1's day.
- Device 2 as Pooja pressed "Report it now": device 1 showed 1 waiting on the service manager and
  the decision card. Device 1 approved: device 2 showed RO-1013 in Bay 4, 11:30 to 14:30, with the
  part arriving 11:30. Each showed within the next refresh.
- Device 2, "Leave this shared day and start a day of my own": back on the role picker with a new
  day of its own at step 1; device 1's day was unchanged.

## Still to try

Two real devices on the hosted copy, where two server copies and private storage are in play,
and the QR code scanned with a phone camera.

## Out of scope

A short code to type by hand. Seeing who else is on the day. Removing a device from a day.
Real sign-in. Deleting old saved versions.
