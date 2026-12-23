# 0020 End-to-end harness; setup problems are reported first

Date: 2026-12-23

## What changed

- New folder `e2e/` with `harness.py` and a README. The harness starts the MCP
  server from the checkout over stdio, calls tools and records checks. It
  refuses to run unless `ADOPT_E2E_CONFIRM_HOST` equals the host of the
  configured API address, so a scenario cannot hit the wrong environment by
  accident. No ids, addresses or names of any real environment are in it.
- `AdoptTools.require_writes()` now checks the configuration first, so an
  incomplete setup is the first thing a write tool reports.
- The generic tests learned the new argument shapes (currency, amount, cron):
  `sample()` now picks the first sample value that fits a pattern.

## How to check

- `.venv/bin/python -m pytest -q`

## Reverting

The scenarios added in 0021 to 0023 use the harness; revert those first.
