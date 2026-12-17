# 0011 Live test: apply and reverse cash on staging

Date: 2026-12-17

## What changed

Docs only: the README's live test log records this run (approved by the user).

On staging (Tela Viva Lab), through the real server with writes on:

1. `ar_apply_cash`: $10.00 of receipt f5f4ba85 ($408.00, 2026-10-28) to
   invoice 1036 (fbf2117a, $477.50 open). Result: group 88f998b0, nothing
   settled. Invoice Adopt open balance 477.50 to 467.50 (QuickBooks balance
   unchanged at 477.50); receipt unapplied 408.00 to 398.00; AR open
   5,281.52 to 5,271.52.
2. `ar_reverse_cash_application` on group 88f998b0: $10.00 restored to
   unapplied. Invoice back to 477.50, receipt 408.00, unapplied total
   343,849.76, AR open 5,281.52, DSO 182.9, invoice ar_state not_started.

The application row stays in the invoice history with reversed_at and
reversed_by (user:fabio@adopt.ai), as the AR design keeps every settlement.

## Reverting

Docs only.
