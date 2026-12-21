# 0002 Adopt logo as the server icon

Date: 2026-12-17

## What changed

- The server's `initialize` info now carries the Adopt logomark (128x128 PNG,
  inlined as a data URI) in `icons`, and `website_url` https://adopt.ai, so
  clients that show server icons (Claude Desktop, Claude.ai connectors and
  others) show the Adopt mark.
- Logo copied from the web UI (`adoptwebui/frontend/public/images/logo.png`),
  scaled to 128px, shipped as package data in `src/adopt_mcp/assets/`.

## How to check

- `.venv/bin/python -m pytest -q tests/test_server_info.py`

## Reverting

Self-contained: reverting removes the icon, the asset and its test.
