"""AR cash application: match inbound bank receipts to open invoices.

Applying cash posts settlements against invoices. An application can be
reversed (ar_reverse_cash_application, admin only), but every write here moves
money in the books, so each is marked destructive and needs writes enabled.
"""
from __future__ import annotations

from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from .client import AdoptError
from .core import FINAL, READ, AdoptTools, tool_errors
from .tools_books import EntityId, Full, WorkstreamId

BankTxnId = Annotated[str, Field(min_length=1, description="The receipt's deposit_id from ar_list_unapplied_cash.")]
InvoiceId = Annotated[str, Field(min_length=1, description="Invoice ID from ar_list_invoices.")]


class Allocation(BaseModel):
    invoice_id: InvoiceId
    amount: Annotated[float, Field(gt=0, allow_inf_nan=False, description="Amount of the receipt to apply to this invoice.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def ar_get_invoice_history(invoice_id: InvoiceId, workstream_id: WorkstreamId = None, full: Full = False) -> dict:
        """One invoice's full timeline: cash applications (with the group_id a
        reversal needs), collection touches, customer replies and agent
        decisions."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ctx.path(ws, f"ar/invoices/{invoice_id}/trajectory"))

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_run_cash_application(entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Run automatic cash application: match inbound receipts to open
        invoices and post the confident matches, as the AR agent does. Requires
        writes to be enabled; only run it when the user asks."""
        ctx.require_writes()  # before the entity lookup: a refused write sends nothing
        eid = await ctx.resolve_entity(entity_id, workstream_id)
        return await ctx.write("ar/cash-application/run", {"entity_id": eid}, workstream_id)

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_apply_cash(
        bank_txn_id: BankTxnId,
        allocations: Annotated[list[Allocation], Field(min_length=1, max_length=100, description="Invoices to settle and how much of the receipt goes to each.")],
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Apply one bank receipt across one or more invoices. The allocations
        must not exceed the receipt. Admin only; requires writes to be enabled.
        Undo with ar_reverse_cash_application."""
        body = {"allocations": [a.model_dump() for a in allocations]}
        return await ctx.write(f"ar/cash/{bank_txn_id}/apply", body, workstream_id)

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_resolve_cash(
        bank_txn_id: BankTxnId,
        resolution: Annotated[
            Literal["not_ar", "returned", "erp_payment"],
            Field(description="not_ar: not a customer payment; returned: the deposit came back; "
                              "erp_payment: already recorded as a payment in QuickBooks (pass payment_id)."),
        ],
        payment_id: Annotated[Optional[str], Field(description="The QuickBooks payment it matches; required for erp_payment.")] = None,
        note: Annotated[Optional[str], Field(max_length=500, description="Why, in a sentence.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Clear an unapplied receipt without applying it to invoices. Admin
        only; requires writes to be enabled."""
        if resolution == "erp_payment" and not payment_id:
            raise AdoptError("erp_payment needs payment_id: the QuickBooks payment this receipt matches.")
        body: dict = {"resolution": resolution}
        if payment_id:
            body["payment_id"] = payment_id
        if note:
            body["note"] = note
        return await ctx.write(f"ar/cash/{bank_txn_id}/resolve", body, workstream_id)

    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_reverse_cash_application(
        group_id: Annotated[str, Field(min_length=1, description="The application's group_id (or its id when it has none), from ar_get_invoice_history.")],
        reason: Annotated[str, Field(min_length=10, max_length=500, description="Why it is reversed. Shown in the history.")],
        debit_id: Annotated[Optional[str], Field(description="The bank debit that returned the deposit, if it bounced.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Reverse one cash application whole, reopening the invoices it
        settled. Admin only; requires writes to be enabled."""
        body: dict = {"reason": reason}
        if debit_id:
            body["debit_id"] = debit_id
        return await ctx.write(f"ar/applications/{group_id}/reverse", body, workstream_id)
