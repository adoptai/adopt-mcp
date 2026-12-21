"""AR (receivables) and AP (payables) read tools."""
from __future__ import annotations

from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import BOOKS, READ, AdoptTools, tool_errors
from .tools_books import EntityId, Full, Limit, Offset, WorkstreamId

Period = Annotated[Optional[str], Field(description="Period, e.g. 2026-11 for a month. Omit for all open items.")]
Query = Annotated[Optional[str], Field(description="Search text: name, number or amount.")]
Direction = Annotated[Optional[Literal["asc", "desc"]], Field(description="Sort direction.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    def path(ws: str, tail: str) -> str:
        return f"{BOOKS}/{ws}/{tail}"

    # -- AR ------------------------------------------------------------------
    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_get_overview(entity_id: EntityId = None, period: Period = None, workstream_id: WorkstreamId = None) -> dict:
        """Receivables overview: total open, overdue and aging buckets, expected
        cash, and what the collections agent is doing."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "ar/overview"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), period=period)

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_get_summary(entity_id: EntityId = None, period: Period = None, workstream_id: WorkstreamId = None) -> dict:
        """Receivables summary figures: open invoices, overdue amount, DSO and
        unapplied cash."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "ar/summary"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), period=period)

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_list_invoices(
        entity_id: EntityId = None,
        bucket: Annotated[str, Field(description="Which invoices: all, open, overdue, paid, disputed.")] = "all",
        customer_id: Annotated[Optional[str], Field(description="Only this customer's invoices.")] = None,
        aging: Annotated[Optional[str], Field(description="Aging bucket, e.g. 1-30, 31-60, 61-90, 90+.")] = None,
        q: Query = None,
        period: Period = None,
        sort: Annotated[Optional[str], Field(description="Sort field, e.g. due_date, amount, customer.")] = None,
        direction: Direction = None,
        limit: Limit = 20,
        offset: Offset = 0,
        full: Full = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Customer invoices with amount, balance due, due date, days overdue and
        collection status."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            path(ws, "ar/invoices"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), bucket=bucket, customer_id=customer_id,
            aging=aging, q=q, period=period, sort=sort, direction=direction, limit=limit, offset=offset,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_list_customers(
        entity_id: EntityId = None,
        q: Query = None,
        period: Period = None,
        sort: Annotated[Optional[str], Field(description="Sort field, e.g. balance, name.")] = None,
        direction: Direction = None,
        limit: Limit = 20,
        offset: Offset = 0,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Customers with their open balance, overdue amount and payment behaviour."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            path(ws, "ar/customers"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), q=q, period=period,
            sort=sort, direction=direction, limit=limit, offset=offset,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_list_unapplied_cash(entity_id: EntityId = None, period: Period = None, full: Full = False, workstream_id: WorkstreamId = None) -> dict:
        """Incoming payments (bank deposits) not yet matched to an invoice, with
        the suggested match when there is one."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "ar/cash/unapplied"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), period=period)

    # -- AP ------------------------------------------------------------------
    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_get_overview(entity_id: EntityId = None, period: Period = None, workstream_id: WorkstreamId = None) -> dict:
        """Payables overview: open and overdue bills, aging, what is due soon and
        what waits for approval."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(path(ws, "ap/overview"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), period=period)

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_list_bills(
        entity_id: EntityId = None,
        bucket: Annotated[str, Field(description="Which bills: all, open, overdue, paid, held.")] = "all",
        vendor_id: Annotated[Optional[str], Field(description="Only this vendor's bills.")] = None,
        aging: Annotated[Optional[str], Field(description="Aging bucket, e.g. 1-30, 31-60, 61-90, 90+.")] = None,
        q: Query = None,
        period: Period = None,
        sort: Annotated[Optional[str], Field(description="Sort field, e.g. due_date, amount, vendor.")] = None,
        direction: Direction = None,
        limit: Limit = 20,
        offset: Offset = 0,
        full: Full = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Vendor bills with amount, balance, due date and status."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            path(ws, "ap/bills"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), bucket=bucket, vendor_id=vendor_id,
            aging=aging, q=q, period=period, sort=sort, direction=direction, limit=limit, offset=offset,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_list_vendors(
        entity_id: EntityId = None,
        q: Query = None,
        period: Period = None,
        sort: Annotated[Optional[str], Field(description="Sort field, e.g. balance, name.")] = None,
        direction: Direction = None,
        limit: Limit = 20,
        offset: Offset = 0,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Vendors with their open balance and spend."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            path(ws, "ap/vendors"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), q=q, period=period,
            sort=sort, direction=direction, limit=limit, offset=offset,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_list_incoming_documents(entity_id: EntityId = None, full: Full = False, workstream_id: WorkstreamId = None) -> dict:
        """Bills and receipts that arrived by email or upload and are being read
        or wait for review before they become bills."""
        ws = await ctx.workstream(workstream_id)
        summary = await ctx.client.get(path(ws, "ap/incoming/summary"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        items = await ctx.client.get(path(ws, "ap/incoming"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        return {"summary": summary, "documents": items}
