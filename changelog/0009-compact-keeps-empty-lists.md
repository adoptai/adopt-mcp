# 0009 Compact results keep a top-level empty list

Date: 2026-12-17

## What changed

- `compact()` no longer drops an empty list at the top level of a result, so
  an empty queue reads as `{"runs": []}` instead of `{}`. Nested empty values
  are still dropped.

## How to check

- `.venv/bin/python -m pytest -q tests/test_reads.py -k compact`
- Live: `scripts/call.py books_list_ledger_runs` prints `{"runs": []}`.

## Reverting

Self-contained.
