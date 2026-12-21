# 0006 AR write-off

Date: 2026-12-17

## What changed

New module `tools_ar_writeoff.py`:

- `ar_write_off_invoice` (write, admin, destructive): write off one
  uncollectible invoice with a reason. No undo from the MCP.

## How to check

- `.venv/bin/python -m pytest -q tests/test_ar_writeoff.py`

## Reverting

Self-contained: revert this commit to remove the tool.
