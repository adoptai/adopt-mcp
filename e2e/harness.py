"""Shared plumbing for the end-to-end scenarios: start the MCP server from this
checkout, call tools, record checks. No environment details live here."""
from __future__ import annotations

import json
import os
import sys
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from mcp import Client, StdioServerParameters

WORKSTREAM = os.environ.get("ADOPT_E2E_WORKSTREAM", "")
ENTITY_LEDGER = os.environ.get("ADOPT_E2E_ENTITY_LEDGER", "")
ENTITY_SYNCED = os.environ.get("ADOPT_E2E_ENTITY_SYNCED", "")

results: list[tuple[bool, str]] = []


def record(ok: bool, text: str) -> bool:
    results.append((bool(ok), text))
    print(("PASS  " if ok else "FAIL  ") + text, flush=True)
    return bool(ok)


def note(text: str) -> None:
    print("NOTE  " + text, flush=True)


def finish() -> int:
    failed = [text for ok, text in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


def text_of(result) -> str:
    return result.content[0].text if result.content else ""


def body(result):
    """A tool result as data; an error result comes back as {"_error": message}."""
    raw = text_of(result)
    if result.is_error:
        return {"_error": raw}
    try:
        return json.loads(raw)
    except ValueError:
        return {"_text": raw}


@asynccontextmanager
async def connect(writes: bool = False, timeout: float = 600):
    """The MCP server from this checkout, over stdio, as an AI app would start it."""
    env = {k: v for k, v in os.environ.items() if k.startswith("ADOPT_") and not k.startswith("ADOPT_E2E_")}
    env.pop("ADOPT_MCP_ALLOW_WRITES", None)
    if writes:
        env["ADOPT_MCP_ALLOW_WRITES"] = "1"
    params = StdioServerParameters(command=sys.executable, args=["-m", "adopt_mcp.server"], env=env)
    async with Client(params, read_timeout_seconds=timeout) as client:
        who = body(await client.call_tool("adopt_whoami", {}))
        host = urlsplit(who.get("api_url") or "").hostname or ""
        expected = os.environ.get("ADOPT_E2E_CONFIRM_HOST", "")
        if not expected or host != expected:
            raise SystemExit(f"Refusing to run: the server points at {host!r}, ADOPT_E2E_CONFIRM_HOST is {expected!r}.")
        if bool(who.get("writes_enabled")) != writes:
            raise SystemExit("Refusing to run: the write switch is not in the state this scenario asked for.")
        yield client


async def call(client, tool: str, **args):
    """Call a tool for the configured workstream; returns the result as data."""
    if WORKSTREAM and "workstream_id" not in args:
        args["workstream_id"] = WORKSTREAM
    return body(await client.call_tool(tool, args))
