# End-to-end scenarios

Scripts that drive the real MCP server over stdio against a real Adopt
environment. They change data, so point them at a test environment only.

Each script reads its targets from the environment and refuses to run unless
`ADOPT_E2E_CONFIRM_HOST` equals the host of the configured API address:

```bash
export ADOPT_MCP_CREDENTIALS=/path/to/credentials.json   # from adopt-mcp-login
export ADOPT_E2E_CONFIRM_HOST=<host of that API address>
export ADOPT_E2E_WORKSTREAM=<workstream id>
export ADOPT_E2E_ENTITY_LEDGER=<an entity kept on the Adopt ledger>
export ADOPT_E2E_ENTITY_SYNCED=<an entity kept in a connected accounting system>
.venv/bin/python e2e/bank_push_in.py
```

No ids, addresses or names of any real environment belong in these files.
