"""AP to the ERP: vendor approvals and held bills.

The AP agent sends bills to the company's ERP (QuickBooks). It holds back a
bill when it needs a person (a new vendor, a doubtful amount), and never adds
a vendor the ERP has not seen without approval. These tools are that person's
side: approving and releasing write to QuickBooks and cannot be undone here.
"""
from __future__ import annotations

from typing import Annotated, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import FINAL, READ, WRITE, AdoptTools, tool_errors
from .tools_books import Full, WorkstreamId

BillId = Annotated[str, Field(min_length=1, description="Bill ID from ap_list_held_bills or ap_list_bills.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_list_vendors_awaiting_approval(workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """Vendors QuickBooks has never seen that hold back bills ready to send.
        Each needs a person to approve adding it, once."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, "ap/erp/vendors-awaiting-approval"))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def ap_list_held_bills(workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """Bills the AP agent held back from QuickBooks, each with its reason,
        until a person releases it."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, "ap/erp/bills-held"))

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ap_approve_vendor(
        vendor_id: Annotated[str, Field(min_length=1, description="Vendor ID from ap_list_vendors_awaiting_approval.")],
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Approve adding a new vendor to QuickBooks, which lets its held bills
        go. You are recorded as the approver. Requires writes to be enabled;
        only when the user approves that vendor."""
        return await ctx.write(f"ap/erp/vendors/{vendor_id}/approve", {}, workstream_id)

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ap_release_bill(
        bill_id: BillId,
        reason: Annotated[Optional[str], Field(max_length=500, description="Why it is fine to send, in a sentence.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Release a held bill so it is sent to QuickBooks. You are recorded as
        the releaser. Requires writes to be enabled; only when the user
        releases that bill."""
        body = {"reason": reason} if reason else {}
        return await ctx.write(f"ap/erp/bills/{bill_id}/release", body, workstream_id)

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ap_retry_bill(bill_id: BillId, workstream_id: WorkstreamId = None) -> dict:
        """Try sending a bill to QuickBooks again after the send gave up or
        parked it, once the cause is fixed. Requires writes to be enabled."""
        return await ctx.write(f"ap/erp/bills/{bill_id}/retry", {}, workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ap_mark_not_bill_payment(
        bank_txn_id: Annotated[str, Field(min_length=1, description="The bank line AP took for a bill payment.")],
        note: Annotated[Optional[str], Field(max_length=500, description="Why, in a sentence.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Tell AP a bank line is not a bill payment; it goes back to
        Transactions to be categorized. Requires writes to be enabled."""
        return await ctx.write(f"ap/payments/{bank_txn_id}/resolve", {"note": note} if note else {}, workstream_id)
