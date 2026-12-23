# 0021 Bank data push-in

Date: 2026-12-23

## What changed

New module `tools_bank_feed.py`, for banks Adopt cannot connect to directly:

- `books_add_bank_account` (write): add a bank account that has no feed.
- `books_add_bank_lines` (write): add up to 200 bank lines to such an
  account. Lines land in Transactions uncategorized, like any bank line.

Safeguards:

- Adopt adds a line every time it is sent. The tool reads what is already in
  the books for the account and date range (including lines someone marked as
  a copy) and skips lines that are already there. Two identical lines in one
  batch both go in.
- Adopt records a line in its account's currency whatever the line says. The
  tool refuses the whole call when the currencies differ.
- If the duplicate check would have to read 5,000 or more existing lines, it
  adds nothing and asks for fewer days.
- A refused line is reported and the rest still go in. A lost connection
  stops the batch and still reports what went in.

## How to check

- `.venv/bin/python -m pytest -q tests/test_bank_feed.py` (12 tests)
- `e2e/bank_push_in.py`: 28 of 28 checks on a test environment. Refusal with
  writes off; add an account; add lines and read them back; re-send (all
  skipped); mixed old and new; two identical new lines; guard off; wrong
  currency; unknown account; a range spanning several days.

Found by the end-to-end run and fixed: a line in another currency was stored
silently in the account's currency.

## Reverting

Self-contained: revert to remove the two tools.
