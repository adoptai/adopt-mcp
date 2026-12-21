"""Talk to the installed Adopt MCP the way an AI app does: start `adopt-mcp`
and speak MCP to it over stdio. Run inside the sandbox by `sandbox.sh test`.

Checks the install end to end: the server starts, names itself, lists its
tools, reads from Adopt as the logged-in user, finds the entity by itself, and
refuses a change while writes are off.
"""
import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError  # noqa: F401  (proves the SDK is the packaged one)

MIN_TOOLS = 60
results: list[tuple[bool, str]] = []


def record(ok: bool, text: str) -> None:
    results.append((ok, text))
    print(("PASS  " if ok else "FAIL  ") + text, flush=True)


def payload(result) -> dict:
    if result.structured_content is not None:
        return result.structured_content
    try:
        return json.loads(result.content[0].text)
    except (ValueError, IndexError):
        return {"text": result.content[0].text if result.content else ""}


async def main() -> int:
    async with Client(StdioServerParameters(command="adopt-mcp"), read_timeout_seconds=120) as client:
        info = client.server_info
        record(info.name == "adopt", f"server answers as {info.name!r} ({info.title}), version {info.version}")
        record(bool(info.icons), "server sends the Adopt logo")

        tools = (await client.list_tools()).tools
        record(len(tools) >= MIN_TOOLS, f"{len(tools)} tools listed")

        who = await client.call_tool("adopt_whoami", {})
        body = payload(who)
        record(not who.is_error and body.get("logged_in") is True,
               f"logged in as {body.get('user_email')} on {body.get('api_url')}")
        record(body.get("writes_enabled") is False, "writes are off")

        # Which client's books? One client: found by itself. Several: the tool
        # must refuse and list them, and the caller names one (as a person
        # would tell their AI app). SANDBOX_WORKSTREAM is that name or ID.
        books = payload(await client.call_tool("books_get_client", {}))
        several = books.get("workstreams") or []
        ws_args: dict = {}
        if several:
            unnamed = await client.call_tool("ar_get_summary", {})
            text = unnamed.content[0].text if unnamed.content else ""
            record(unnamed.is_error and "pass workstream_id" in text,
                   f"{len(several)} clients and none named: the tool refuses and lists them")
            wanted = os.environ.get("SANDBOX_WORKSTREAM", "")
            match = [w for w in several if wanted and wanted in (w.get("id"), w.get("name"))]
            record(len(match) == 1, f"client chosen by the caller: {wanted or '(none given: pass --workstream)'}")
            if len(match) != 1:
                return finish()
            ws_args = {"workstream_id": match[0]["id"]}
        else:
            record(bool((books.get("workstream") or {}).get("id")), "the only client's books were found")

        entities = payload(await client.call_tool("books_list_entities", ws_args))
        names = [e.get("name") for e in entities.get("entities", [])]
        record(bool(names), f"entities read: {names}")

        summary = await client.call_tool("ar_get_summary", ws_args)
        body = payload(summary)
        record(not summary.is_error and "total_open" in body,
               f"AR summary read with no entity passed: open {body.get('total_open')}")

        income = await client.call_tool("books_get_income_statement", {**ws_args, "fiscal_ytd": True})
        record(not income.is_error, "income statement read")

        refused = await client.call_tool("ar_pause_customer", {"customer_id": "sandbox-check", "reason": "sandbox check"})
        text = refused.content[0].text if refused.content else ""
        record(refused.is_error and "Writes are off" in text, "a change is refused while writes are off")

    return finish()


def finish() -> int:
    failed = [text for ok, text in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
