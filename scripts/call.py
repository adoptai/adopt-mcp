"""Call one tool over stdio and print its full JSON result (or the error).

    .venv/bin/python scripts/call.py books_list_transactions '{"queue": "to_confirm"}' > out.json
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


async def main(name: str, args: dict) -> int:
    params = StdioServerParameters(
        command=str(ROOT / ".venv/bin/adopt-mcp"), args=[],
        env={k: v for k, v in os.environ.items() if k.startswith("ADOPT_")},
    )
    async with Client(params, read_timeout_seconds=300) as client:
        result = await client.call_tool(name, args)
    text = "".join(getattr(c, "text", "") for c in result.content)
    if result.is_error:
        print(json.dumps({"error": text}))
        return 1
    body = result.structured_content
    if body is None:
        try:
            body = json.loads(text)
        except ValueError:
            body = {"text": text}
    print(json.dumps(body, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})))
