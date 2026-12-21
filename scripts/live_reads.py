"""Call every read tool over stdio against the live API and summarise each
result (ok/error, size, top-level keys). Full results go to a JSON file for
inspection. Usage: .venv/bin/python scripts/live_reads.py [out.json] [tool ...]"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent

CALLS = [
    ("adopt_whoami", {}),
    ("books_list_entities", {}),
    ("books_get_overview", {}),
    ("books_list_data_sources", {}),
    ("books_list_transactions", {"limit": 5}),
    ("books_list_transactions", {"status": "proposed", "limit": 3}),
    ("books_get_transaction_activity", {}),
    ("books_list_bank_accounts", {}),
    ("books_get_ledger_readiness", {}),
    ("books_get_balance_sheet", {}),
    ("books_get_income_statement", {"fiscal_ytd": True}),
    ("books_get_cash_flow", {"fiscal_ytd": True}),
    ("ar_get_overview", {}),
    ("ar_get_summary", {}),
    ("ar_list_invoices", {"limit": 5}),
    ("ar_list_customers", {"limit": 5}),
    ("ar_list_unapplied_cash", {}),
    ("ap_get_overview", {}),
    ("ap_list_bills", {"limit": 5}),
    ("ap_list_vendors", {"limit": 5}),
    ("ap_list_incoming_documents", {}),
    ("close_get_profile", {}),
    ("close_list_periods", {}),
    ("close_get_overview", {"period": "2026-11"}),
    ("close_get_summary", {"period": "2026-11"}),
]


def payload(result):
    if result.structured_content is not None:
        return result.structured_content
    text = "".join(getattr(c, "text", "") for c in result.content)
    try:
        return json.loads(text)
    except ValueError:
        return text


def summarise(result) -> str:
    if result.is_error:
        return "ERROR " + " ".join(getattr(c, "text", "") for c in result.content)[:400]
    sc = payload(result)
    text = json.dumps(sc, default=str)
    keys = list(sc.keys())[:12] if isinstance(sc, dict) else type(sc).__name__
    return f"ok {len(text):>7} chars  keys={keys}"


async def main(argv: list[str]) -> int:
    out_path = Path(argv[0]) if argv else ROOT / "live_reads.json"
    only = set(argv[1:])
    calls = [c for c in CALLS if not only or c[0] in only]
    params = StdioServerParameters(
        command=str(ROOT / ".venv/bin/adopt-mcp"), args=[],
        # The MCP SDK client passes only a safe default environment; forward ours.
        env={k: v for k, v in os.environ.items() if k.startswith("ADOPT_")},
    )
    dump = []
    failed = 0
    async with Client(params, read_timeout_seconds=180) as client:
        for name, args in calls:
            t = time.monotonic()
            result = await client.call_tool(name, args)
            line = summarise(result)
            failed += line.startswith("ERROR")
            print(f"{name:32} {json.dumps(args):38} {time.monotonic() - t:5.1f}s  {line}")
            dump.append({"tool": name, "args": args, "is_error": result.is_error,
                         "result": payload(result) if not result.is_error
                         else [getattr(c, "text", "") for c in result.content]})
    out_path.write_text(json.dumps(dump, indent=2, default=str))
    print(f"\n{len(calls) - failed}/{len(calls)} ok. Full results: {out_path}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
