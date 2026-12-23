# adopt-mcp

MCP server for the Adopt platform: Books, Fino, AR/AP, the close and financial
statements. Lets Claude, Codex, Gemini or any MCP client read (and later manage)
what is in Adopt.

Status: 73 tools: 42 reads, Ask Fino, and 30 changes that refuse unless writes
are enabled (11 of them marked destructive). Tested live on Adopt staging;
production was checked read-only.

## Setup

```bash
cd ~/dev/adopt-mcp
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Log in

The MCP assumes no environment. You must give it the address of the Adopt API
you mean (staging, production, a local stack) and a login for it.

1. In that Adopt environment, open the `/zapi` page and create a personal
   access token. Copy the client ID and secret.
2. Run, in your own terminal:

```bash
~/dev/adopt-mcp/.venv/bin/adopt-mcp-login --api-url https://<your Adopt API address>
```

It asks for the client ID and the secret (hidden), checks them against that
API, and saves all three to `~/.config/adopt-mcp/credentials.json` (readable by
you only). Options: `--workstream-id`, `--entity-id`.

Environment variables override the file: `ADOPT_API_URL`, `ADOPT_CLIENT_ID`,
`ADOPT_CLIENT_SECRET`, `ADOPT_WORKSTREAM_ID`, `ADOPT_ENTITY_ID`,
`ADOPT_MCP_TIMEOUT`, `ADOPT_MCP_CREDENTIALS` (file path).

Required: the API address (https, or http for localhost) and the login. Until
both are given and well formed, every tool refuses and lists what is missing;
nothing falls back to a default. Check the setup at any time:

```bash
~/dev/adopt-mcp/.venv/bin/adopt-mcp --check
```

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
| Routines (recurring Fino jobs) | `fino_routines_status`, `fino_list_routines`, `fino_get_routine`, `fino_list_routine_runs` |
| Categories | `books_list_categories` |
| Ledger | `books_list_ledger_runs`, `books_get_ledger_run`, `books_list_ledger_entries` |
| AR cash and collections | `ar_get_invoice_history`, `ar_list_tasks`, `ar_list_sending_needs_you`, `ar_get_send_preview` |
| AP to QuickBooks | `ap_list_vendors_awaiting_approval`, `ap_list_held_bills` |
| Writes: review (gated) | `books_set_category`, `books_confirm_transactions`, `ar_record_promise`, `ar_mark_disputed`, `ar_resolve_dispute`, `ar_pause_customer`, `ar_unpause_customer`, `ar_mark_touch_sent`, `ar_discard_touch`, `ar_cancel_send`, `ar_complete_task`, `ap_mark_not_bill_payment`, `books_add_bank_account`, `books_add_bank_lines`, `fino_create_routine`, `fino_update_routine`, `fino_pause_routine`, `fino_resume_routine`, `fino_run_routine_now` |
| Writes: final (gated, destructive) | `books_update_ledger`, `ar_run_cash_application`, `ar_apply_cash`, `ar_resolve_cash`, `ar_reverse_cash_application`, `ar_write_off_invoice`, `ap_approve_vendor`, `ap_release_bill`, `ap_retry_bill`, `ar_send_touch`, `fino_delete_routine` |

Entity: tools that work on one legal entity take `entity_id`. Leave it out when
the books have a single entity (it is found and used) or you saved a default
with `adopt-mcp-login --entity-id`. With several entities and none chosen, the
tool refuses and lists them. A saved entity is only used for its own workstream.

Results are compact by default: empty fields and the source system's raw
record are dropped. List tools take `full: true` for everything.
`books_list_transactions` covers the current month unless you pass a month or
dates (a missing end of the range is filled in). Its `queue` filter matches the
Transactions page: waiting, to_confirm, ready (confirmed, not posted), handled,
in_accounting, in_ledger (posted), excluded.

## Writes

Off by default. Every write tool refuses with "Writes are off" until the server
runs with `ADOPT_MCP_ALLOW_WRITES=1` (or `"allow_writes": true` in the
credentials file). Set it in the client config, e.g. for Claude Code:

```bash
claude mcp add --scope user adopt -e ADOPT_MCP_ALLOW_WRITES=1 -- /path/to/adopt-mcp/.venv/bin/adopt-mcp
```

Whether a variable exported in your shell reaches the server depends on the
client. Claude Code passes its terminal's environment to stdio servers
(checked 2026-12-21): `export ADOPT_MCP_ALLOW_WRITES=1` turns writes on for a
Claude Code session started from that terminal, so never put it in a shell
profile. The MCP SDK's own client passes only a short safe list, which is why
the scripts here forward `ADOPT_*` themselves. `adopt_whoami` and
`adopt-mcp --check` both say whether writes are on.

Final writes are marked destructive, so clients ask before each call. They
post or send something the MCP cannot take back:

- `books_update_ledger` posts the synced books into the Adopt ledger (not
  QuickBooks). Safe to repeat; it waits for the run's report.
- `ar_run_cash_application`, `ar_apply_cash`, `ar_resolve_cash` settle or
  clear receipts; `ar_reverse_cash_application` undoes an application.
- `ar_write_off_invoice` writes an invoice off. No undo.
- `ap_approve_vendor`, `ap_release_bill`, `ap_retry_bill` write to QuickBooks.
- `ar_send_touch` emails a customer. Preview it with `ar_get_send_preview` and
  get a yes for that touch first.

`books_confirm_transactions` never posts; `books_update_ledger` does that.
`learn` is off unless asked, so the MCP does not teach vendor rules by
accident. Close sign-off and period lock are never exposed: a person signs off
in Adopt.

`fino_ask` starts a real Fino conversation (it uses an agent run). Reading the
Books overview moves your "last visit" marker, as opening the page does.

## Bank lines, routines and ledger entries

- **Bank data push-in.** For a bank Adopt cannot connect to, add the account
  with `books_add_bank_account` and its lines with `books_add_bank_lines`.
  Re-sending a range is safe: lines already in the books are skipped. The
  lines must be in the account's currency.
- **Routines.** A routine is a question Fino is re-asked on a schedule. They
  must be switched on for the organisation by Adopt; `fino_routines_status`
  says whether they are. Read a run's result with `fino_get_answer` and the
  run's conversation id.
- **Ledger entries.** `books_list_ledger_entries` shows the journal entries
  behind one account. Take the account id from a line of the balance sheet or
  income statement. Nothing here writes or edits a journal entry.

## Changes

Each change is one commit with one file in [`changelog/`](changelog/), so any
change can be cherry-picked or reverted alone. Tool groups are self-contained
`src/adopt_mcp/tools_*.py` modules that register themselves. See
[CHANGELOG.md](CHANGELOG.md).

## Test

```bash
.venv/bin/python -m pytest -q                      # mocked unit tests
.venv/bin/python scripts/smoke.py adopt_whoami      # real server over stdio, live API
.venv/bin/python scripts/smoke.py books_get_overview '{"month": "2025-11"}'
.venv/bin/python scripts/live_reads.py              # every read tool, live, with a summary
.venv/bin/python scripts/call.py ar_get_summary     # one tool, full JSON result
```

End-to-end scenarios that drive the real server against a test environment
are in [`e2e/`](e2e/); they change data, so read `e2e/README.md` first.

Live write tests run so far on staging (Tela Viva Lab), 2026-12-17: pause then
unpause collections for Travis Waldron (state restored); set category
(`software_it`, unchanged) and confirm on "HubSpot Starter CRM" $90, which moved
it from to_confirm to ready, attributed to you, and posted nothing.
Apply then reverse cash: $10.00 of a $408.00 receipt applied to invoice 1036
with `ar_apply_cash` (Adopt open balance 477.50 to 467.50, QuickBooks
untouched), then `ar_reverse_cash_application` put the invoice, the receipt,
unapplied cash and AR open ($5,281.52) back as they were. The history keeps the
application marked reversed, both attributed to you.

Claude Code as the client (2026-12-17): `claude -p --mcp-config ... --strict-mcp-config`
connected, made 17 read calls across whoami, entities, data sources, transactions,
the three statements, AR, AP, close and Fino, and summarised them correctly. It
skipped `books_get_overview` by itself because that call moves your "last visit"
marker. With writes off, its `books_set_category` attempt was refused and it did
not retry.

The token's `sub` is the token's own client ID, so the API sees it as its own
user; writes are still attributed to your email (`user:<you>`).
