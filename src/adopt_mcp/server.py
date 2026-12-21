"""The Adopt MCP server.

Run over stdio for Claude Code, Codex, Gemini CLI and other MCP clients:

    adopt-mcp            # stdio
    adopt-mcp --http     # streamable HTTP on 127.0.0.1:8765/mcp

Tools are grouped by Books section. Read tools never change data. Write tools
are registered but refuse to run unless ADOPT_MCP_ALLOW_WRITES is on.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import importlib
import logging
import pkgutil
import sys
from importlib import resources
from types import ModuleType
from typing import Optional

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import Icon

from .client import AdoptError
from .config import ConfigValidator, Settings, load_settings
from .core import BOOKS, READ, AdoptTools, tool_errors

INSTRUCTIONS = """\
Tools for the Adopt platform: Books (bookkeeping), the Fino finance agent, AR,
AP, the close and financial statements. Books data lives in a workstream (the
client's books) and may hold several legal entities. Tools that work on one
entity take entity_id; leave it out when the books have a single entity or a
default is saved. With several entities and none chosen a tool refuses and
lists them: ask the user which one, never pick for them. Start with
adopt_whoami, then books_get_client to find the workstream and
books_list_entities for the entities. Amounts are in the entity's currency; never add figures across
currencies. Write tools refuse unless writes are enabled on the server; never
enable them or retry a write without the user's say-so.
"""


def tool_modules() -> list[ModuleType]:
    """Every adopt_mcp.tools_* module, in name order. A new tool group is one
    new module with a register(mcp, ctx) function and nothing else to edit, so
    each group can be added, cherry-picked or reverted on its own."""
    package = importlib.import_module(__package__)
    names = sorted(m.name for m in pkgutil.iter_modules(package.__path__) if m.name.startswith("tools_"))
    return [importlib.import_module(f"{__package__}.{name}") for name in names]


WEBSITE_URL = "https://adopt.ai"
LOGO = "adopt-logo-128.png"


def server_icons() -> list[Icon]:
    """The Adopt logomark, inlined as a data URI so clients need no network fetch."""
    png = resources.files("adopt_mcp").joinpath("assets", LOGO).read_bytes()
    src = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return [Icon(src=src, mime_type="image/png", sizes=["128x128"])]


def build_server(settings: Optional[Settings] = None, transport: Optional[httpx.AsyncBaseTransport] = None) -> MCPServer:
    settings = settings or load_settings()
    ctx = AdoptTools(settings, transport)
    mcp = MCPServer(
        name="adopt",
        title="Adopt platform",
        instructions=INSTRUCTIONS,
        version="0.1.0",
        website_url=WEBSITE_URL,
        icons=server_icons(),
    )
    mcp.adopt = ctx  # type: ignore[attr-defined]  # handy in tests

    # -- account -------------------------------------------------------------
    @mcp.tool(annotations=READ)
    @tool_errors
    async def adopt_whoami() -> dict:
        """Check the login and show who the MCP is acting as: user, email, org and API URL."""
        await ctx.client.token()
        body = await ctx.client.post("/v1/users/validate-token")
        return {
            "logged_in": bool(body.get("valid")),
            "user_id": body.get("user_id"),
            "user_email": body.get("user_email"),
            "org_id": body.get("org_id"),
            "api_url": settings.api_url,
            "writes_enabled": settings.allow_writes,
        }

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_client() -> dict:
        """The Books workstream (the client's books) for this org. If the org has
        several, lists them so you can pass workstream_id to other tools."""
        return await ctx.client.get(f"{BOOKS}/client")

    for module in tool_modules():
        module.register(mcp, ctx)
    return mcp


def check(settings: Settings) -> int:
    """`adopt-mcp --check`: say whether the configuration is complete and the login works."""
    problems = ConfigValidator(settings).problems()
    if problems:
        print("Not ready. Missing or wrong:", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 2

    async def who() -> dict:
        ctx = AdoptTools(settings)
        try:
            await ctx.client.token()
            return await ctx.client.post("/v1/users/validate-token")
        finally:
            await ctx.client.aclose()

    try:
        body = asyncio.run(who())
    except (AdoptError, httpx.HTTPError) as exc:
        print(f"Configuration is complete, but the login failed: {exc}", file=sys.stderr)
        return 1
    print(f"Ready. API {settings.api_url}, logged in as {body.get('user_email') or body.get('user_id')}, "
          f"writes {'on' if settings.allow_writes else 'off'}.")
    return 0


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Adopt MCP server")
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--check", action="store_true", help="check the configuration and the login, then exit")
    args = parser.parse_args(argv)
    # httpx logs every request at INFO; keep stderr for real problems.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = load_settings()
    if args.check:
        raise SystemExit(check(settings))
    # An incomplete setup still starts, so the AI app can show the reason: every
    # tool refuses and names what is missing. It never falls back to a default.
    for problem in ConfigValidator(settings).problems():
        print(f"adopt-mcp: not set up: {problem}", file=sys.stderr)
    server = build_server(settings)
    if args.http:
        server.run("streamable-http", host="127.0.0.1", port=args.port)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
