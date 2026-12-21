"""Month-end close read tools."""
from __future__ import annotations

from typing import Annotated, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import BOOKS, READ, AdoptTools, tool_errors
from .tools_books import EntityId, WorkstreamId

ClosePeriod = Annotated[str, Field(description="Close period as YYYY-MM.", pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
RunId = Annotated[str, Field(description="Close run ID, from close_get_overview or close_list_periods.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    def path(ws: str, tail: str) -> str:
        return f"{BOOKS}/{ws}/close/{tail}"

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_get_profile(
        entity_id: EntityId = None,
        include_checklist: Annotated[bool, Field(description="Include the full checklist template (large).")] = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Whether the month-end close is set up for an entity, and its settings
        (reviewers, deadlines, versions). The checklist template is left out
        unless include_checklist is true."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(path(ws, "profile"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        if not include_checklist and isinstance(body, dict) and "bundle" in body:
            bundle = body.pop("bundle")
            body["checklist"] = "omitted; call again with include_checklist=true" if bundle else None
        return body

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_list_periods(entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Close periods (months) with their status: not started, in progress,
        in review, locked."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(path(ws, "periods"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        return body if isinstance(body, dict) else {"periods": body}

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_get_overview(period: ClosePeriod, entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """One month's close: progress, tasks and reconciliations by status, what
        needs the viewer, and the run ID for that month."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "overview"), period=period, entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_get_summary(period: ClosePeriod, entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Headline figures for one month's close: done versus open items,
        blockers and days to deadline."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "summary"), period=period, entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_list_tasks(run_id: RunId, entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Checklist tasks in a close run, with owner, status and due date."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(path(ws, "tasks"), run_id=run_id, entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        return body if isinstance(body, dict) else {"tasks": body}

    @mcp.tool(annotations=READ)
    @tool_errors
    async def close_list_reconciliations(run_id: RunId, entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Account reconciliations in a close run: ledger versus statement
        balance, difference and status."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(path(ws, "recons"), run_id=run_id, entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        return body if isinstance(body, dict) else {"reconciliations": body}
