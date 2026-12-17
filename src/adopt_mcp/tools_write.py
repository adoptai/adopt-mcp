"""Write tools. Every one refuses to run unless writes are enabled
(ADOPT_MCP_ALLOW_WRITES=1 or "allow_writes": true in the credentials file).

Deliberately absent: anything that posts to the ledger or the accounting
system (Update ledger, cash application, write-offs), AP approvals and bill
releases to the ERP, sending collection emails, and close sign-off or lock.
Those need a person in Adopt.
"""
from __future__ import annotations

from typing import Annotated, Optional

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from .client import AdoptError
from .core import BOOKS, AdoptTools, tool_errors
from .tools_books import WorkstreamId

WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

Learn = Annotated[bool, Field(description="Also teach this vendor's category for future lines. Off unless the user asks.")]
Reason = Annotated[str, Field(min_length=3, max_length=500, description="Why, in a sentence. Shown in the history.")]
IsoDate = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$", description="Date as YYYY-MM-DD.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    def require_writes() -> None:
        if not ctx.settings.allow_writes:
            raise AdoptError(
                "Writes are off for this MCP server, so nothing was changed. To allow changes, "
                "restart it with ADOPT_MCP_ALLOW_WRITES=1."
            )

    def path(ws: str, tail: str) -> str:
        return f"{BOOKS}/{ws}/{tail}"

    # -- transactions --------------------------------------------------------
    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def books_set_category(
        transaction_ids: Annotated[list[str], Field(min_length=1, max_length=500, description="Transaction IDs from books_list_transactions.")],
        classification_group: Annotated[str, Field(min_length=1, description="Category group, from books_list_categories, e.g. software or meals.")],
        classification_code: Annotated[Optional[str], Field(description="Specific category code within the group, from books_list_categories.")] = None,
        learn: Learn = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Set the category on one or more transactions in Books. Does not post
        to the ledger or the accounting system. Requires writes to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        body: dict = {"transaction_ids": transaction_ids, "classification_group": classification_group, "learn": learn}
        if classification_code:
            body["classification_code"] = classification_code
        return await ctx.client.post(path(ws, "transactions/set-category"), json=body)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def books_confirm_transactions(
        transaction_ids: Annotated[list[str], Field(min_length=1, max_length=200, description="Transaction IDs whose proposed category and posting account you confirm.")],
        learn: Learn = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Confirm transactions' proposed category and posting account, as a
        reviewer does in Books. Never posts: updating the ledger stays a person's
        step in Adopt. Returns the confirmed IDs and any skipped with the reason.
        Requires writes to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.post(path(ws, "transactions/confirm"), json={"transaction_ids": transaction_ids, "learn": learn})

    # -- AR ------------------------------------------------------------------
    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_record_promise(
        invoice_id: Annotated[str, Field(description="Invoice ID from ar_list_invoices.")],
        promised_on: IsoDate,
        amount: Annotated[Optional[float], Field(gt=0, description="Promised amount, if less than the full balance.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Record a customer's promise to pay an invoice by a date. Collections
        then wait for that date. Requires writes to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        body: dict = {"promised_on": promised_on}
        if amount is not None:
            body["amount"] = amount
        return await ctx.client.post(path(ws, f"ar/invoices/{invoice_id}/promise"), json=body)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_mark_disputed(
        invoice_id: Annotated[str, Field(description="Invoice ID from ar_list_invoices.")],
        reason: Reason,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Flag an invoice as disputed by the customer; collections stop chasing
        it. Undo with ar_resolve_dispute. Requires writes to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.post(path(ws, f"ar/invoices/{invoice_id}/dispute"), json={"reason": reason})

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_resolve_dispute(
        invoice_id: Annotated[str, Field(description="Invoice ID from ar_list_invoices.")],
        reason: Reason,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Clear a dispute on an invoice so collections resume. Requires writes
        to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.post(path(ws, f"ar/invoices/{invoice_id}/resolve-dispute"), json={"reason": reason})

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_pause_customer(
        customer_id: Annotated[str, Field(description="Customer ID from ar_list_customers.")],
        reason: Reason,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Pause collections for a customer: no reminders go out until resumed.
        Undo with ar_unpause_customer. Requires writes to be enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.post(path(ws, f"ar/customers/{customer_id}/pause"), json={"reason": reason})

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def ar_unpause_customer(
        customer_id: Annotated[str, Field(description="Customer ID from ar_list_customers.")],
        reason: Reason,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Resume collections for a paused customer. Requires writes to be
        enabled."""
        require_writes()
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.post(path(ws, f"ar/customers/{customer_id}/unpause"), json={"reason": reason})
