# 0003 Tool groups plug in on their own; shared write gate

Date: 2026-12-17

## What changed

- `server.py` registers every `adopt_mcp/tools_*.py` module it finds, in name
  order. A new tool group is one new module with `register(mcp, ctx)` and
  nothing else to edit, so each group can be cherry-picked or reverted alone.
- The write gate moved to `AdoptTools.require_writes()`, with `ctx.write()`
  (gate, resolve workstream, POST) and the `WRITE` / `FINAL` annotations in
  `core.py`. `FINAL` marks writes that cannot be taken back from the MCP
  (destructive hint on, so clients ask before each call).
- New regression test `tests/test_write_gate.py`: every non-read tool in every
  module must refuse while writes are off and send nothing to the API. New
  write modules are covered automatically.

## How to check

- `.venv/bin/python -m pytest -q` (58 tests); the tool list is unchanged.

## Reverting

Later write modules (0004 on) use `ctx.write` and `FINAL` from this change;
revert them first, or keep this one.
