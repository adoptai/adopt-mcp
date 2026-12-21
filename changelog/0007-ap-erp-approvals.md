# 0007 AP approvals and held bills

Date: 2026-12-17

## What changed

New module `tools_ap_erp.py`:

- `ap_list_vendors_awaiting_approval`, `ap_list_held_bills` (read).
- `ap_approve_vendor` (write, destructive): approve adding a new vendor to
  QuickBooks; the caller is recorded as approver.
- `ap_release_bill` (write, destructive): release a held bill to QuickBooks.
- `ap_retry_bill` (write, destructive): retry a bill send that gave up.
- `ap_mark_not_bill_payment` (write): send a bank line AP took for a bill
  payment back to Transactions.

## How to check

- `.venv/bin/python -m pytest -q tests/test_ap_erp.py`
- Live, read only: both queues are empty on staging (Tela Viva Lab).

## Reverting

Self-contained: revert this commit to remove the six tools.
