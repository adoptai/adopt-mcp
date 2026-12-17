# 0001 Initial Adopt MCP server (v0.1.0)

Date: 2026-12-17

## What changed

- stdio and streamable-HTTP MCP server (`adopt-mcp`) on the Python MCP SDK 2.3
  (`MCPServer`).
- Login with a Frontegg personal access token (`adopt-mcp-login`), exchanged at
  `POST /v1/users/api-token`, cached until expiry, re-login once on a 401.
- Read tools for every Books section: client and workstreams, overview,
  entities, data sources, transactions (queue filter, date ranges), activity,
  bank accounts, ledger readiness, balance sheet, income statement, cash flow,
  categories; AR (overview, summary, invoices, customers, unapplied cash); AP
  (overview, bills, vendors, incoming documents); close (profile, periods,
  overview, summary, tasks, reconciliations).
- Ask Fino: `fino_ask` and `fino_get_answer` over the agent harness.
- Gated write tools, refused unless `ADOPT_MCP_ALLOW_WRITES=1`: set category,
  confirm transactions, AR promise to pay, dispute and resolve, pause and
  unpause collections.
- Compact results by default (`full=true` for everything).

## How to check

- `.venv/bin/python -m pytest -q` (55 mocked tests).
- `.venv/bin/python scripts/live_reads.py` against staging.
- Verified live on staging (Tela Viva Lab): 25 read tools, Fino, the write gate,
  pause/unpause, set category and confirm; Claude Code as the client.

## Reverting

Base commit; nothing to revert to.
