# 0024 Fino answers carry their tables

Date: 2026-12-23

## What changed

In `tools_fino.py`:

- Fino draws tables with a tool rather than in its text, so an answer could
  say "the table above" and carry no figures. `fino_ask` and
  `fino_get_answer` now return those tables under `tables`, each with its
  column labels and rows.
- An answer and its tables are taken from the turn asked about, not from the
  whole conversation, so an earlier turn's answer can be read back.
- Adopt can report a turn as RUNNING while it saves a finished answer. Once
  the turn is over the tools report `FINISHED`.
- `fino_get_answer` says it also reads a routine run's result.

Found by the ledger-entries end-to-end run.

## How to check

- `.venv/bin/python -m pytest -q tests/test_fino_tables.py`
- Live on a test environment: a question asking for a table came back with
  `tables` holding four columns and three rows, status `FINISHED`.

## Reverting

Self-contained.
