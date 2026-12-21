"""Update ledger: project an entity's synced books into its Adopt ledger.

This is the "Update ledger" button on Financials. It reads the entity's synced
GL feed and posts entries into the Adopt ledger; it does not write to
QuickBooks. A run is safe to repeat (entries are keyed by their source
document, so a second run posts nothing new), but entries it posts cannot be
taken back from here, so the write is marked destructive.
"""
from __future__ import annotations

import asyncio
import time
from typing import Annotated, Optional

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from .core import READ, AdoptTools, tool_errors
from .tools_books import EntityId, Full, WorkstreamId

# Posts entries (destructive), but a repeat posts nothing new (idempotent).
POST = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=True)
POLL_S = 3.0
DONE = {"succeeded", "failed", "stalled"}

RunId = Annotated[str, Field(min_length=1, description="Run ID from books_update_ledger or books_list_ledger_runs.")]
Months = Annotated[
    Optional[list[Annotated[str, Field(pattern=r"^\d{4}-\d{2}$")]]],
    Field(description="Limit the run to these months (YYYY-MM). Leave out for everything synced."),
]
WaitSeconds = Annotated[int, Field(ge=0, le=600, description="How long to wait for the run to finish; 0 returns as soon as it starts.")]


def run_status(run: object) -> Optional[str]:
    return run.get("status") if isinstance(run, dict) else None


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_ledger_runs(
        entity_id: EntityId = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 20,
        workstream_id: WorkstreamId = None,
        full: Full = False,
    ) -> dict:
        """Recent Update ledger runs, newest first, with their status
        (queued, running, succeeded, failed, stalled)."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, "ledger/projections"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), limit=limit)

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_ledger_run(run_id: RunId, workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """One Update ledger run and its report. Read the report, not only the
        status: ties_out says every line read was accounted for, complete says
        the ledger now holds all of it."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, f"ledger/projections/{run_id}"))

    @mcp.tool(annotations=POST)
    @tool_errors
    async def books_update_ledger(
        entity_id: EntityId = None,
        months: Months = None,
        wait_seconds: WaitSeconds = 120,
        workstream_id: WorkstreamId = None,
        full: Full = False,
    ) -> dict:
        """Update ledger for one entity, as the button on Financials does: post
        the synced books into the entity's Adopt ledger. Does not write to
        QuickBooks. Check books_get_ledger_readiness first; a run is refused
        while another is in flight. Safe to repeat. Requires writes to be
        enabled; only run it when the user asks to update the ledger."""
        ctx.require_writes()  # before the entity lookup: a refused write sends nothing
        eid = await ctx.resolve_entity(entity_id, workstream_id)
        started = await ctx.write("ledger/projections", {"entity_id": eid, "months": months or []}, workstream_id)
        run_id = started.get("run_id") if isinstance(started, dict) else None
        if not run_id or wait_seconds == 0:
            return started
        ws = await ctx.workstream(workstream_id)
        deadline = time.monotonic() + wait_seconds
        run = started
        while time.monotonic() < deadline:
            run = await ctx.client.get(ctx.path(ws, f"ledger/projections/{run_id}"))
            if run_status(run) in DONE:
                return run
            await asyncio.sleep(POLL_S)
        return {"run_id": run_id, "status": run_status(run) or "running",
                "note": "Still running; check later with books_get_ledger_run.", "run": run}
