# adopt-mcp

MCP server for the Adopt platform: Books, Fino, AR/AP, the close and financial
statements. Lets Claude, Codex, Gemini or any MCP client read (and later manage)
what is in Adopt.

Status: 30 read tools for every Books section and Fino, tested live on
staging. 7 write tools, which refuse to run unless writes are enabled.

## Setup

```bash
cd ~/dev/adopt-mcp
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Log in

1. In Adopt (staging: https://staging-adopt-frontend-adopt-dev-ws-3000.adopt.ai/zapi),
   create a personal access token. Copy the client ID and secret.
2. Run, in your own terminal:

```bash
~/dev/adopt-mcp/.venv/bin/adopt-mcp-login
```

It asks for the client ID and the secret (hidden), checks them against the API,
and saves them to `~/.config/adopt-mcp/credentials.json` (readable by you only).
Options: `--api-url` (default: staging backend), `--workstream-id`, `--entity-id`.

Environment variables override the file: `ADOPT_API_URL`, `ADOPT_CLIENT_ID`,
`ADOPT_CLIENT_SECRET`, `ADOPT_WORKSTREAM_ID`, `ADOPT_ENTITY_ID`,
`ADOPT_MCP_CREDENTIALS` (file path).

## Connect a client

Claude Code:

```bash
claude mcp add --scope user adopt -- /path/to/adopt-mcp/.venv/bin/adopt-mcp
```

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.adopt]
command = "/path/to/adopt-mcp/.venv/bin/adopt-mcp"
```

Gemini CLI (`~/.gemini/settings.json`): add
`"mcpServers": {"adopt": {"command": "/path/to/adopt-mcp/.venv/bin/adopt-mcp"}}`.

Any client that speaks streamable HTTP: `adopt-mcp --http` serves
`http://127.0.0.1:8765/mcp`.

## Tools

| Area | Tools |
| --- | --- |
| Account | `adopt_whoami`, `books_get_client` |
| Books | `books_get_overview`, `books_list_entities`, `books_list_data_sources`, `books_list_transactions`, `books_get_transaction_activity`, `books_list_bank_accounts`, `books_get_ledger_readiness` |
| Statements | `books_get_balance_sheet`, `books_get_income_statement`, `books_get_cash_flow` |
| AR | `ar_get_overview`, `ar_get_summary`, `ar_list_invoices`, `ar_list_customers`, `ar_list_unapplied_cash` |
| AP | `ap_get_overview`, `ap_list_bills`, `ap_list_vendors`, `ap_list_incoming_documents` |
| Close | `close_get_profile`, `close_list_periods`, `close_get_overview`, `close_get_summary`, `close_list_tasks`, `close_list_reconciliations` |
| Fino | `fino_ask`, `fino_get_answer` |
| Categories | `books_list_categories` |
| Writes (gated) | `books_set_category`, `books_confirm_transactions`, `ar_record_promise`, `ar_mark_disputed`, `ar_resolve_dispute`, `ar_pause_customer`, `ar_unpause_customer` |

Results are compact by default: empty fields and the source system's raw
record are dropped. List tools take `full: true` for everything.
`books_list_transactions` covers the current month unless you pass a month or
dates (a missing end of the range is filled in). Its `queue` filter matches the
Transactions page: waiting, to_confirm, ready (confirmed, not posted), handled,
in_accounting, in_ledger (posted), excluded.

## Writes

Off by default. Every write tool refuses with "Writes are off" until the server
runs with `ADOPT_MCP_ALLOW_WRITES=1` (or `"allow_writes": true` in the
credentials file). MCP clients do not pass your shell environment to the
server, so set it in the client config, e.g. for Claude Code:

```bash
claude mcp add --scope user adopt -e ADOPT_MCP_ALLOW_WRITES=1 -- /path/to/adopt-mcp/.venv/bin/adopt-mcp
```

`books_confirm_transactions` never posts: updating the ledger stays a person's
step in Adopt. `learn` is off unless asked, so the MCP does not teach vendor
rules by accident. Not exposed on purpose: ledger posting, cash application,
write-offs, AP approvals and bill releases, sending collection emails, and close
sign-off or lock.

`fino_ask` starts a real Fino conversation (it uses an agent run). Reading the
Books overview moves your "last visit" marker, as opening the page does.

## Test

```bash
.venv/bin/python -m pytest -q                      # mocked unit tests
.venv/bin/python scripts/smoke.py adopt_whoami      # real server over stdio, live API
.venv/bin/python scripts/smoke.py books_get_overview '{"month": "2025-11"}'
.venv/bin/python scripts/live_reads.py              # every read tool, live, with a summary
.venv/bin/python scripts/call.py ar_get_summary     # one tool, full JSON result
```

Live write tests run so far on staging (Tela Viva Lab), 2026-12-17: pause then
unpause collections for Travis Waldron (state restored); set category
(`software_it`, unchanged) and confirm on "HubSpot Starter CRM" $90, which moved
it from to_confirm to ready, attributed to you, and posted nothing.

Claude Code as the client (2026-12-17): `claude -p --mcp-config ... --strict-mcp-config`
connected, made 17 read calls across whoami, entities, data sources, transactions,
the three statements, AR, AP, close and Fino, and summarised them correctly. It
skipped `books_get_overview` by itself because that call moves your "last visit"
marker. With writes off, its `books_set_category` attempt was refused and it did
not retry.

The token's `sub` is the token's own client ID, so the API sees it as its own
user; writes are still attributed to your email (`user:<you>`).
