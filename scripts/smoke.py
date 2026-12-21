"""Launch the MCP server over stdio like a real client would, list its tools
and call the ones named on the command line.

    .venv/bin/python scripts/smoke.py                       # list tools
    .venv/bin/python scripts/smoke.py adopt_whoami          # call a tool
    .venv/bin/python scripts/smoke.py books_get_overview '{"month": "2025-11"}'

Prints a short, truncated view of each result. Never prints credentials.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
MAX = 4000


def _show(result) -> str:
    if result.structured_content is not None:
        text = json.dumps(result.structured_content, indent=2, default=str)
    else:
        text = "\n".join(getattr(c, "text", str(c)) for c in result.content)
    return text if len(text) <= MAX else text[:MAX] + f"\n... [{len(text)} chars total]"


async def main(argv: list[str]) -> int:
    params = StdioServerParameters(
        command=str(ROOT / ".venv/bin/adopt-mcp"), args=[],
        # The MCP SDK client passes only a safe default environment; forward ours.
        env={k: v for k, v in os.environ.items() if k.startswith("ADOPT_")},
    )
    async with Client(params, read_timeout_seconds=180) as client:
        tools = await client.list_tools()
        names = [t.name for t in tools.tools]
        print(f"{len(names)} tools: {', '.join(names)}")
        i = 0
        status = 0
        while i < len(argv):
            name = argv[i]
            args = {}
            if i + 1 < len(argv) and argv[i + 1].startswith("{"):
                args = json.loads(argv[i + 1])
                i += 1
            i += 1
            result = await client.call_tool(name, args)
            flag = "ERROR" if result.is_error else "ok"
            print(f"\n== {name} {args or ''} -> {flag}")
            print(_show(result))
            status |= int(bool(result.is_error))
        return status


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
