"""Books read tools: overview, entities, data sources, transactions, ledger
and financial statements."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Optional

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .core import BOOKS, READ, AdoptTools, tool_errors

WorkstreamId = Annotated[Optional[str], Field(description="Books workstream ID. Omit to use the configured one.")]
EntityId = Annotated[Optional[str], Field(description="Legal entity ID (see books_list_entities). Leave out when the books have one entity or a default is saved; with several entities and no default, the tool refuses and lists them.")]
Month = Annotated[Optional[str], Field(description="Month as YYYY-MM.", pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
IsoDate = Annotated[Optional[str], Field(description="Date as YYYY-MM-DD.", pattern=r"^\d{4}-\d{2}-\d{2}$")]
Limit = Annotated[int, Field(ge=1, le=200, description="Rows per page, 1 to 200.")]
Offset = Annotated[int, Field(ge=0, description="Rows to skip, for paging.")]
Full = Annotated[bool, Field(description="Return every field, including empty ones and the source system's raw record.")]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    def ws_path(ws: str, tail: str) -> str:
        return f"{BOOKS}/{ws}/{tail}"

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_overview(month: Month = None, entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """The Books Overview page: the month's figures (cash, money in and out,
        what is handled or waiting), what changed since the last visit, and the
        categorizer's recent runs. Reading it moves the caller's 'last visit'
        marker, as opening the page does."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ws_path(ws, "overview"), month=month, entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_entities(workstream_id: WorkstreamId = None) -> dict:
        """The legal entities in the books: name, type, country, currency,
        fiscal year and ownership. Each entity has its own ledger."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(ws_path(ws, "entities"), heal="false")
        return body if isinstance(body, dict) else {"entities": body}

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_data_sources(full: Full = False, workstream_id: WorkstreamId = None) -> dict:
        """Where the books' data comes from: connected systems (QuickBooks, Xero,
        banks via Plaid, Stripe...) with their sync status, plus uploaded files."""
        ws = await ctx.workstream(workstream_id)
        sources = await ctx.client.get(f"{BOOKS}/data-sources", workstream_id=ws)
        connections = await ctx.client.get("/v1/books/connections", workstream_id=ws)
        return {"data_sources": sources, "connections": connections}

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_transactions(
        entity_id: EntityId = None,
        month: Month = None,
        date_from: IsoDate = None,
        date_to: IsoDate = None,
        status: Annotated[
            Optional[Literal["uncategorized", "proposed", "confirmed", "posted"]],
            Field(description="uncategorized: nothing proposed yet; proposed: a category is suggested and waits for review; confirmed: reviewed, not yet in the ledger system; posted: in the ledger system."),
        ] = None,
        q: Annotated[Optional[str], Field(description="Search text: vendor, description or amount.", max_length=120)] = None,
        source: Annotated[Optional[str], Field(description="Only rows from this source, e.g. plaid, qbo, upload.", max_length=40)] = None,
        category: Annotated[Optional[str], Field(description="Category key, e.g. software_subscriptions.")] = None,
        account_id: Annotated[Optional[str], Field(description="Only rows on this bank or card account.")] = None,
        queue: Annotated[
            Optional[Literal["waiting", "to_confirm", "ready", "handled", "in_accounting", "in_ledger", "excluded", "transfers", "differs"]],
            Field(description="Where the line stands on the Transactions page: waiting (asks a person something), to_confirm (category and posting account proposed, awaiting confirm), ready (confirmed, not yet posted), handled, in_accounting, in_ledger (posted), excluded; transfers and differs cut across them."),
        ] = None,
        needs_category: Annotated[bool, Field(description="Only rows that still need a category.")] = False,
        needs_account: Annotated[bool, Field(description="Only rows that still need a chart-of-accounts account.")] = False,
        unknown_vendors: Annotated[bool, Field(description="Only rows whose vendor is not recognised.")] = False,
        limit: Limit = 50,
        offset: Offset = 0,
        full: Full = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Bank, card and ledger transactions with their category, proposed
        posting and review status, plus money-in/out totals and counts by
        status. Without month or dates it covers the current month only; for
        everything pass date_from 2000-01-01 (a missing date_to means today).
        Page with limit and offset."""
        ws = await ctx.workstream(workstream_id)
        if date_from and not date_to:
            date_to = date.today().isoformat()
        elif date_to and not date_from:
            date_from = "2000-01-01"
        return await ctx.client.get(
            ws_path(ws, "transactions"),
            entity_id=await ctx.resolve_entity(entity_id, workstream_id), month=month, date_from=date_from, date_to=date_to,
            status=status, q=q, source=source, category=category, account_id=account_id, queue=queue,
            needs_category="true" if needs_category else None,
            needs_account="true" if needs_account else None,
            unknown_vendors="true" if unknown_vendors else None,
            limit=limit, offset=offset,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_transaction_activity(entity_id: EntityId = None, full: Full = False, workstream_id: WorkstreamId = None) -> dict:
        """Recent activity on transactions: what was categorized, confirmed or
        posted, and by whom (person or agent)."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ws_path(ws, "transactions/activity"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_balance_sheet(
        entity_id: EntityId = None,
        as_of: Annotated[IsoDate, Field(description="Balance sheet date, YYYY-MM-DD. Omit for today.")] = None,
        period_from: Annotated[IsoDate, Field(description="Start of the period for comparison figures, YYYY-MM-DD.")] = None,
        fiscal_ytd: Annotated[bool, Field(description="Use the fiscal year to date.")] = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Balance sheet: assets, liabilities and equity as of a date."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            ws_path(ws, "financials/balance-sheet"), entity_id=await ctx.resolve_entity(entity_id, workstream_id), as_of=as_of,
            period_from=period_from, period="fiscal_ytd" if fiscal_ytd else None,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_income_statement(
        entity_id: EntityId = None,
        date_from: IsoDate = None,
        date_to: IsoDate = None,
        fiscal_ytd: Annotated[bool, Field(description="Use the fiscal year to date.")] = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Income statement (profit and loss): revenue, expenses and net income
        for a date range."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            ws_path(ws, "financials/income-statement"), entity_id=await ctx.resolve_entity(entity_id, workstream_id),
            date_from=date_from, date_to=date_to, period="fiscal_ytd" if fiscal_ytd else None,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_cash_flow(
        entity_id: EntityId = None,
        date_from: IsoDate = None,
        date_to: IsoDate = None,
        fiscal_ytd: Annotated[bool, Field(description="Use the fiscal year to date.")] = False,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Cash flow statement: operating, investing and financing cash flows for
        a date range."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(
            ws_path(ws, "financials/cash-flow"), entity_id=await ctx.resolve_entity(entity_id, workstream_id),
            date_from=date_from, date_to=date_to, period="fiscal_ytd" if fiscal_ytd else None,
        )

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_get_ledger_readiness(entity_id: EntityId = None, workstream_id: WorkstreamId = None) -> dict:
        """Whether the ledger is ready to produce statements, and what is
        missing (chart of accounts, opening balances, unposted items)."""
        ws = await ctx.workstream(workstream_id)
        return await ctx.client.get(ws_path(ws, "ledger/readiness"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_bank_accounts(entity_id: EntityId = None, full: Full = False, workstream_id: WorkstreamId = None) -> dict:
        """One entity's bank and card accounts, with their source and the
        chart-of-accounts account each one maps to."""
        ws = await ctx.workstream(workstream_id)
        body = await ctx.client.get(ws_path(ws, "bank-accounts"), entity_id=await ctx.resolve_entity(entity_id, workstream_id))
        return body if isinstance(body, dict) else {"bank_accounts": body}

    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_categories(
        group: Annotated[Optional[str], Field(description="Only the codes in this category group.")] = None,
    ) -> dict:
        """The categories Books uses: groups (e.g. software, meals) and the codes
        within them. Use these values with books_set_category."""
        body = await ctx.client.get(f"{BOOKS}/mcc-taxonomy", group=group)
        return body if isinstance(body, dict) else {"categories": body}

