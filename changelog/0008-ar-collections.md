# 0008 AR collections: tasks and drafted touches

Date: 2026-12-17

## What changed

New module `tools_ar_collections.py`:

- `ar_list_tasks`, `ar_list_sending_needs_you`, `ar_get_send_preview` (read).
- `ar_send_touch` (write, destructive): send one drafted collection email to
  the customer from the routed mailbox. Its description tells the agent to
  show the preview and get the user's yes for that touch first.
- `ar_cancel_send` (write): cancel a queued send.
- `ar_mark_touch_sent` (write): record that the user sent it themselves.
- `ar_discard_touch` (write): discard a draft with a reason.
- `ar_complete_task` (write): close an AR task as done or dismissed.

Not included: send-again, confirm-sent, and answering customer replies.

## How to check

- `.venv/bin/python -m pytest -q tests/test_ar_collections.py`
- Live, read only: staging (Tela Viva Lab) has no AR tasks and sending from
  Adopt is off (`enabled: false`), so a live send would be refused.

## Reverting

Self-contained: revert this commit to remove the eight tools.
