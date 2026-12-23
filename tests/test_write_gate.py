"""Every write tool, in every tools_* module, refuses while writes are off and
sends nothing to the API. New write modules are covered without editing this."""
import re

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.core import WRITES_OFF

ASK_TOOLS = {"fino_ask"}  # asks Fino a question; not a write to the books


def sample(schema: dict, defs: dict):
    """A value that satisfies a tool argument's JSON schema."""
    if "$ref" in schema:
        return sample(defs[schema["$ref"].split("/")[-1]], defs)
    if "anyOf" in schema:
        return sample(next(s for s in schema["anyOf"] if s.get("type") != "null"), defs)
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "string":
        pattern = schema.get("pattern")
        if not pattern:
            return "x" * max(schema.get("minLength", 1), 12)
        # A date, a month, an amount, a currency, a cron schedule: the first that fits.
        for candidate in ("2026-01-01", "2026-01", "1.00", "USD", "0 9 * * 1", "x" * 12):
            if re.fullmatch(pattern, candidate):
                return candidate
        raise AssertionError(f"no sample for pattern {pattern}")
    if kind in ("number", "integer"):
        return 1
    if kind == "boolean":
        return False
    if kind == "array":
        return [sample(schema["items"], defs)] * max(schema.get("minItems", 1), 1)
    if kind == "object":
        return {k: sample(v, defs) for k, v in schema.get("properties", {}).items() if k in schema.get("required", [])}
    raise AssertionError(f"no sample for {schema}")


async def write_tools(server):
    tools = await server.list_tools()
    return [t for t in tools if t.annotations and not t.annotations.read_only_hint and t.name not in ASK_TOOLS]


async def test_there_are_write_tools(server):
    assert len(await write_tools(server)) >= 7


async def test_every_write_tool_refuses_when_writes_are_off(server, api):
    for tool in await write_tools(server):
        schema = tool.input_schema
        args = {k: sample(v, schema.get("$defs", {})) for k, v in schema["properties"].items()
                if k in schema.get("required", [])}
        with pytest.raises(ToolError, match="Writes are off"):
            await server.call_tool(tool.name, args)
    assert WRITES_OFF.startswith("Writes are off")
    assert not [c for c in api.calls if c.request.url.path != "/v1/users/api-token"], "a write reached the API"
