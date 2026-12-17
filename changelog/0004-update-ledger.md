# 0004 Update ledger

Date: 2026-12-17

## What changed

New module `tools_ledger.py`:

- `books_update_ledger` (write, destructive, idempotent): the Update ledger
  button on Financials. Starts a run that posts the entity's synced books
  into its Adopt ledger (`POST /ledger/projections`), then polls up to
  `wait_seconds` (default 120) and returns the run's report. Does not write to
  QuickBooks. Safe to repeat; refused with 409 while a run is in flight or
  while the entity is not on a ledger.
- `books_list_ledger_runs`, `books_get_ledger_run` (read): run history and one
  run's report (`ties_out`, `complete`).

## How to check

- `.venv/bin/python -m pytest -q tests/test_ledger.py`
- Live, read only: `scripts/call.py books_list_ledger_runs` (Tela Viva Lab on
  staging has no runs yet and `on_ledger: false`, so a live update would be
  refused until the entity is put on a ledger).

## Reverting

Self-contained: revert this commit to remove the three tools.
