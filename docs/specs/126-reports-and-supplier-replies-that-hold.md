# 126 Reports and supplier replies that hold

**Status:** Built · **Owner:** Anjali Rajput (rules and code), danikadelacroix (port) · **Depends on:** 005, 113, 117, 118, 123 · **Code:** `backend/stalls.py`, `backend/app.py`, `frontend/src/usePoll.ts`, `frontend/src/roles/`

## Why

Anjali Rajput found that a busy shop day could lose work the demo never showed losing. A
technician who found a part missing while another stall waited for the manager was told to report
it later, and the job kept "running" on the board without its part. A part that arrived late, or a
supplier reply sent twice from a weak phone connection, could leave a job started from its old time
or answered twice.

She wrote the rules and the code in four stages on her branch. The rules for reports, approvals and
jobs waiting on a part went into [118](118-audit-fixes.md) (rules 1 and 3). This spec holds the rest,
and records what the port left out.

## Rules

1. Every supplier event (late, cannot supply, a reply, "it is here") names the request it answers and
   that request's revision. The same event sent twice changes nothing the second time. An event for a
   request that has since changed is refused (409) with a message to refresh.
2. A receipt sent again from a tab that holds an older day is kept, not lost.
3. When a part arrives after the job's planned start, the job is re-timed from the arrival, using the
   work already done on that car.
4. Each plan option also says what would happen if nobody re-planned and the shop simply waited for
   that option's source (`same_source_wait`). No screen shows it yet.
5. A screen never has two refreshes in flight, and it refreshes when its tab is shown again.
6. On the technician's screen a reported part reads "Reported missing. Waiting for the service
   manager", and reporting it does not wait for another stall's decision.

## API

| Method | Path | Change |
|---|---|---|
| POST | `/api/shortages` | Saves a report without planning (118 rule 1). |
| POST | `/api/late/*`, `/api/requests/*` | Each body carries `request_id` and `request_revision`. `409` when the request has changed. |
| POST | `/api/proposals/{id}/approve` | `id` is a string; the body needs `plan_version`. |
| GET | `/api/roles` | Parts and technician items carry `request`. Jobs carry `parts_blocked`; parts carry `reported_missing`. |

## Acceptance checks

| # | Check | Test |
|---|---|---|
| A1 | Rule 1: a repeat changes nothing, a changed request is refused | `test_a_new_time_the_plan_can_absorb_is_recorded_and_confirms_the_request`, `test_refused_eta_does_not_delay_replacement` |
| A2 | Rule 6 through the three roles | `test_the_three_role_handoff` |
| A3 | Rule 2 | `test_receipt_retry_from_an_old_day_revision_preserves_receipt` |
| A4 | Rule 3 | `test_retiming_a_held_car_uses_its_actual_work_history`, `test_an_overdue_unreceived_job_replans_without_assuming_it_started` |
| A5 | A rehearsal resets cleanly and keeps the chosen source | `test_a_rehearsal_keeps_the_source_fixed_and_resets_cleanly` |

## Left out of the port

Her polish of the old single-page screens, the fixed-source toggle on the stall card, and the
walkthrough text, because the role screens (122) replaced those views. Rule 4's data stays so a
screen can use it later.
