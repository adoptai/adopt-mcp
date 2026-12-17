"""AR write-off: close an uncollectible invoice. There is no undo from here."""
from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import FINAL, AdoptTools, tool_errors
from .tools_books import WorkstreamId


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=FINAL)
    @tool_errors
    async def ar_write_off_invoice(
        invoice_id: Annotated[str, Field(min_length=1, description="Invoice ID from ar_list_invoices.")],
        reason: Annotated[str, Field(min_length=3, max_length=500, description="Why it is uncollectible. Shown in the history.")],
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Write off one invoice as uncollectible. Admin only. Cannot be undone
        from the MCP; only do it when the user names the invoice and asks for a
        write-off. Requires writes to be enabled."""
        return await ctx.write(f"ar/invoices/{invoice_id}/write-off", {"reason": reason}, workstream_id)
