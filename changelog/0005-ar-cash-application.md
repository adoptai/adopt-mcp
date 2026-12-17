# 0005 AR cash application

Date: 2026-12-17

## What changed

New module `tools_ar_cash.py`:

- `ar_get_invoice_history` (read): an invoice's timeline (cash applications
  with their group_id, touches, replies, agent decisions).
- `ar_run_cash_application` (write): run automatic cash application for the
  entity, posting the confident matches.
- `ar_apply_cash` (write, admin): apply one receipt (`deposit_id` from
  `ar_list_unapplied_cash`) across invoice allocations.
- `ar_resolve_cash` (write, admin): clear a receipt as `not_ar`, `returned`,
  or `erp_payment` (needs `payment_id`, checked before calling the API).
- `ar_reverse_cash_application` (write, admin): reverse one application group,
  reopening its invoices. The undo for `ar_apply_cash`.

All writes are marked destructive and need writes enabled.

## How to check

- `.venv/bin/python -m pytest -q tests/test_ar_cash.py`
- Live, read only: `scripts/call.py ar_get_invoice_history '{"invoice_id": "..."}'`.

## Reverting

Self-contained: revert this commit to remove the five tools.
