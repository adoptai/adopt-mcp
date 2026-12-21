# 0013 Entity is never guessed: one is used, several must be chosen

Date: 2026-12-20

## What changed

- New `AdoptTools.resolve_entity()`. Every tool that takes `entity_id` now
  sends one, chosen in this order: the `entity_id` passed; the saved default,
  only when the call is for the configured workstream; the books' only entity
  (read once per workstream and remembered).
- With several entities and none chosen the tool fails and lists them by name
  and ID, and nothing is read or changed. Books with no entity say so.
- Before, a tool called without an entity and with no saved default sent no
  entity at all, and the saved default was used even for another workstream.
- `books_list_bank_accounts` gained `entity_id` (the only list endpoint that
  accepts the filter and lacked it).
- `books_update_ledger` and `ar_run_cash_application` check the write switch
  before looking the entity up, so a refused write still sends nothing.
- Server instructions tell the agent to ask the user which entity, never pick.

Tools that act on one invoice, bill, receipt or touch take no entity: the ID
already belongs to one. The AP held-bills, vendors-awaiting, AR sending queue
and data-source lists have no entity filter in the Adopt API.

## How to check

- `.venv/bin/python -m pytest -q tests/test_entity.py`
- Live on staging with no saved entity: `ar_get_summary` found Tela Viva Lab's
  single entity and returned AR open $5,281.52.

## Reverting

Self-contained. Reverting brings back the silent default.
