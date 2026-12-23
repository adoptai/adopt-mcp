"""Routines: a question Fino re-asks for one client's books on a schedule.

A routine belongs to the person who made it and runs as them. Each run is a
Fino conversation whose answer can be read back. Routines are switched on per
organisation in Adopt; while they are off every tool here answers that they
are not enabled.
"""
from __future__ import annotations

from typing import Annotated, Optional

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from .client import AdoptError
from .core import FINAL, READ, WRITE, AdoptTools, tool_errors
from .tools_books import WorkstreamId

ROUTINES = "/v1/routines"
# Starts something new each time it is called, so it is not safe to repeat blindly.
START = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True)

RoutineId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", description="Routine id, from fino_list_routines or fino_create_routine.")]
Cron = Annotated[str, Field(
    pattern=r"^\s*\S+\s+\S+\s+\S+\s+\S+\s+\S+\s*$",
    description="When it runs, as five cron fields: minute hour day-of-month month day-of-week. "
                "Adopt accepts only these forms: every day '0 9 * * *', weekdays '0 9 * * 1-5', one day a week "
                "'0 9 * * 1' (0 is Sunday, 6 is Saturday), one date a month '0 8 1 * *' (day 1 to 28, or L for the "
                "last day), every 5, 10, 15 or 30 minutes '*/15 * * * *', and every 1, 2, 3, 4, 6 or 12 hours "
                "'0 */2 * * *' (hourly is '0 * * * *').",
)]
Timezone = Annotated[str, Field(min_length=1, max_length=64, description="IANA time zone the schedule is read in, e.g. UTC or America/New_York.")]
Name = Annotated[str, Field(min_length=1, max_length=120, description="A short name people will recognize.")]
Prompt = Annotated[str, Field(min_length=1, max_length=4000, description="The question or instruction Fino gets on every run, in plain language.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def fino_routines_status() -> dict:
        """Whether routines (scheduled Fino questions) are switched on for this
        organisation. If not, only Adopt's own staff can switch them on: no tool
        here can, and the other routine tools will answer "not enabled"."""
        return await ctx.client.get(f"{ROUTINES}/enabled")

    @mcp.tool(annotations=READ)
    @tool_errors
    async def fino_list_routines(workstream_id: WorkstreamId = None) -> dict:
        """The routines you can see for one client's books (your own, and for an
        admin those shared with admins): id, name, prompt, cron_expr, timezone,
        paused, next_run_at (UTC; absent while paused) and last_run."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ROUTINES, workstream_id=ws)

    @mcp.tool(annotations=READ)
    @tool_errors
    async def fino_get_routine(routine_id: RoutineId) -> dict:
        """One routine: id, name, prompt, cron_expr, timezone, paused (with
        paused_reason when Adopt paused it), next_run_at in UTC, last_run and
        the number of runs."""
        return await ctx.client.get(f"{ROUTINES}/{routine_id}")

    @mcp.tool(annotations=READ)
    @tool_errors
    async def fino_list_routine_runs(
        routine_id: RoutineId,
        limit: Annotated[int, Field(ge=1, le=100, description="Runs per page, newest first.")] = 20,
        before: Annotated[Optional[str], Field(max_length=200, description="The `next` value from the previous page, for older runs.")] = None,
    ) -> dict:
        """A routine's runs, newest first. Each has a status (running, done,
        failed, skipped or stopped), a reason when it did not finish, and the
        conversation_id it produced, absent until the run has started one.
        When a run is done, read its answer with fino_get_answer and that
        conversation_id. `next` is present only when there are older runs."""
        return await ctx.client.get(f"{ROUTINES}/{routine_id}/runs", limit=limit, before=before)

    @mcp.tool(annotations=START)
    @tool_errors
    async def fino_create_routine(
        name: Name,
        prompt: Prompt,
        cron_expr: Cron,
        timezone: Timezone = "UTC",
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Create a routine: Fino will be asked `prompt` for this client's books
        on the schedule, as you. Returns the routine with its id. If you already
        have one with that name, the new one is numbered ("name 2"), so check
        fino_list_routines before retrying. Requires writes to be enabled; only
        create one when the user asks for a recurring job."""
        ctx.require_writes()
        ws = await ctx.workstream(workstream_id)
        body = {"workstream_id": ws, "name": name, "prompt": prompt, "cron_expr": " ".join(cron_expr.split()),
                "timezone": timezone, "surface": "books"}
        return await ctx.client.post(ROUTINES, json=body)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def fino_update_routine(
        routine_id: RoutineId,
        name: Optional[Name] = None,
        prompt: Optional[Prompt] = None,
        cron_expr: Optional[Cron] = None,
        timezone: Optional[Timezone] = None,
    ) -> dict:
        """Change a routine's name, prompt, schedule or time zone. Only what you
        pass changes. Requires writes to be enabled."""
        ctx.require_writes()
        body = {k: v for k, v in (("name", name), ("prompt", prompt), ("timezone", timezone)) if v is not None}
        if cron_expr is not None:
            body["cron_expr"] = " ".join(cron_expr.split())
        if not body:
            raise AdoptError("Nothing to change: pass a name, prompt, cron_expr or timezone.")
        return await ctx.client.request("PATCH", f"{ROUTINES}/{routine_id}", json=body)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def fino_pause_routine(routine_id: RoutineId) -> dict:
        """Pause a routine: it keeps its schedule but does not run until
        resumed. Requires writes to be enabled."""
        ctx.require_writes()
        return await ctx.client.post(f"{ROUTINES}/{routine_id}/pause")

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def fino_resume_routine(routine_id: RoutineId) -> dict:
        """Resume a paused routine. Requires writes to be enabled."""
        ctx.require_writes()
        return await ctx.client.post(f"{ROUTINES}/{routine_id}/resume")

    @mcp.tool(annotations=START)
    @tool_errors
    async def fino_run_routine_now(routine_id: RoutineId) -> dict:
        """Run a routine once now, outside its schedule. It starts a real Fino
        run and returns the routine, not the run: watch it with
        fino_list_routine_runs. Refused while a run is still going. Requires
        writes to be enabled."""
        ctx.require_writes()
        return await ctx.client.post(f"{ROUTINES}/{routine_id}/run")

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def fino_delete_routine(routine_id: RoutineId) -> dict:
        """Delete a routine for good. Its schedule stops and its runs are no
        longer listed; this cannot be undone from here. Requires writes to be enabled; only when the user asks to
        delete that routine."""
        ctx.require_writes()
        return await ctx.client.request("DELETE", f"{ROUTINES}/{routine_id}")
