# 0012 No assumed environment; a validator gates every tool

Date: 2026-12-20

## What changed

- The built-in staging address is gone. `Settings.api_url` has no default, so
  the MCP never assumes staging, dev or production.
- New `ConfigValidator` (in `config.py`) checks that every required value was
  given and is well formed: the API address (https; http only for localhost)
  and a login (client ID and secret, or an access token). It also reports a
  timeout that is not a positive number instead of crashing at startup.
- `AdoptTools.client` runs the validator before creating the API client, so no
  tool reaches Adopt until the setup is complete. A tool called before that
  fails with one message listing every missing or wrong value and the fix.
- The server still starts when the setup is incomplete, so the AI app can show
  that message; it also prints the problems to stderr.
- `adopt-mcp --check` validates the setup and tries the login, then exits
  (0 ready, 1 login failed, 2 setup incomplete).
- `adopt-mcp-login` now needs `--api-url` (or `ADOPT_API_URL`).

## Who must act

Anyone relying on the old default must pass the API address. A credentials
file written by `adopt-mcp-login` already holds it, so existing logins keep
working.

## How to check

- `.venv/bin/python -m pytest -q tests/test_config.py`
- `ADOPT_MCP_CREDENTIALS=/nonexistent .venv/bin/adopt-mcp --check` lists the
  missing values and exits 2.

## Reverting

Self-contained. Reverting brings the staging default back.
