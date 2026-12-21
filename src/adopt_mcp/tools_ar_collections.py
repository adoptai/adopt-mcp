"""AR collections: the AR agent's tasks and drafted collection touches.

The AR agent drafts collection emails ("touches") and raises tasks for people.
A person either sends a draft from the routed mailbox (ar_send_touch, which
emails the customer), records that they sent it themselves
(ar_mark_touch_sent), or discards it. Sending reaches a customer and cannot be
taken back, so it is marked destructive and must only follow the user's
explicit say-so for that touch.
"""
from __future__ import annotations

from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import FINAL, READ, WRITE, AdoptTools, tool_errors
from .tools_books import EntityId, Full, WorkstreamId

TouchId = Annotated[str, Field(min_length=1, description="Touch ID from ar_get_invoice_history or ar_list_sending_needs_you.")]
Subject = Annotated[Optional[str], Field(max_length=200, description="Replace the drafted subject.")]
Body = Annotated[Optional[str], Field(max_length=20000, description="Replace the drafted body.")]


def copy(subject: Optional[str], body: Optional[str]) -> dict:
    return {k: v for k, v in (("subject", subject), ("body", body)) if v is not None}


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_list_tasks(entity_id: EntityId = None, workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """Open AR tasks the agent raised for a person, with who they are
        assigned to."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, "ar/tasks"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_list_sending_needs_you(workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """Collection emails waiting on a person: drafts to approve, sends that
        failed, possible legal notices. enabled=false means sending from Adopt
        is off for this workstream."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, "ar/sending/needs-you"))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_get_send_preview(touch_id: TouchId, workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """The drafted email for one touch as it would be sent: from, to,
        subject and body. Show it to the user before any send."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, f"ar/touches/{touch_id}/send-preview"))

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_send_touch(touch_id: TouchId, subject: Subject = None, body: Body = None, workstream_id: WorkstreamId = None) -> dict:
        """Send one drafted collection email to the customer from the routed
        mailbox. This emails a real customer and cannot be unsent. Only call it
        after showing the user ar_get_send_preview and getting their yes for
        this touch. Requires writes to be enabled."""
        return await ctx.write(f"ar/touches/{touch_id}/send", copy(subject, body), workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_cancel_send(touch_id: TouchId, workstream_id: WorkstreamId = None) -> dict:
        """Cancel a send that is queued but not yet out. Requires writes to be
        enabled."""
        return await ctx.write(f"ar/touches/{touch_id}/cancel-send", {}, workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_mark_touch_sent(touch_id: TouchId, subject: Subject = None, body: Body = None, workstream_id: WorkstreamId = None) -> dict:
        """Record that the user sent this touch themselves (Adopt sends
        nothing). Pass the subject and body they actually sent if they changed
        the draft. Requires writes to be enabled."""
        return await ctx.write(f"ar/touches/{touch_id}/mark-sent", copy(subject, body), workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_discard_touch(
        touch_id: TouchId,
        reason: Annotated[str, Field(min_length=3, max_length=500, description="Why it is not sent. Shown in the history.")],
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Discard one drafted touch with a reason. Requires writes to be
        enabled."""
        return await ctx.write(f"ar/touches/{touch_id}/discard", {"reason": reason}, workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_complete_task(
        action_id: Annotated[str, Field(min_length=1, description="Task ID from ar_list_tasks.")],
        outcome: Annotated[Literal["done", "dismissed"], Field(description="done when handled, dismissed when not needed.")] = "done",
        note: Annotated[Optional[str], Field(max_length=500, description="What was done, in a sentence.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Close an AR task as done or dismissed. Requires writes to be
        enabled."""
        body: dict = {"outcome": outcome}
        if note:
            body["note"] = note
        return await ctx.write(f"ar/tasks/{action_id}/complete", body, workstream_id)
