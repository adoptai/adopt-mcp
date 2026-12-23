# 0023 Ledger entries

Date: 2026-12-23

## What changed

New module `tools_ledger_entries.py`:

- `books_list_ledger_entries` (read): one chart account's journal entries in
  a date range, newest first, with paging. It is the detail behind a figure
  on a statement. The account id comes from a line of
  `books_get_balance_sheet` or `books_get_income_statement`.

Dates and their order are checked before the call, and an account code given
in place of an id is refused with where to find the id. The description says
two things the entries do not show: lines that came from bank transactions
are left out by Adopt, and an entry with no currency reads as USD.

There is no tool that writes or edits a journal entry: Adopt has no such
endpoint.

## How to check

- `.venv/bin/python -m pytest -q tests/test_ledger_entries.py`
- `e2e/ledger_entries.py`: 16 of 16 checks on a test environment. On books
  kept in a connected accounting system, every account with a balance
  returned entries that add up to the statement figure; paging returned each
  entry once; an empty range returned an empty list; with two entities and
  none named the tool refused and listed them. Fino, asked about the same
  account, gave the same entries and total, and said it cannot edit, move,
  reverse or delete a journal entry.

Not tested: entries on an Adopt-ledger entity that has posted figures.

## Reverting

Self-contained: revert to remove the tool.
