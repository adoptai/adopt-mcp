# 0022 Routines: recurring Fino jobs

Date: 2026-12-23

## What changed

New module `tools_routines.py`. A routine is a question Fino is re-asked for
one client's books on a schedule; each run is a Fino conversation.

- Read: `fino_routines_status`, `fino_list_routines`, `fino_get_routine`,
  `fino_list_routine_runs`.
- Write: `fino_create_routine`, `fino_update_routine`, `fino_pause_routine`,
  `fino_resume_routine`, `fino_run_routine_now`.
- Destructive: `fino_delete_routine`.

Routines are switched on per organisation by Adopt. While they are off, every
tool but the status one answers that they are not enabled.

Limits follow Adopt's own: a 120-character name, a 4,000-character prompt, and
the schedule forms Adopt accepts (daily, weekdays, one weekday, one date a
month, fixed intervals). Routine ids are restricted to letters, digits, `-`
and `_` before they are placed in a URL.

## How to check

- `.venv/bin/python -m pytest -q tests/test_routines.py` (18 tests)
- `e2e/routines.py`: 28 of 28 checks on a test environment with routines on.
  Create and read back; refuse bad schedules; edit name, schedule and prompt
  separately; pause and resume; run now, wait for the run and read its
  answer; delete and confirm it is gone. With routines off: 19 of 19, every
  tool answers "not enabled".

Not exercised live: a run fired by the schedule itself, failed or skipped
runs, paging through older runs.

## Reverting

Self-contained: revert to remove the ten tools.
