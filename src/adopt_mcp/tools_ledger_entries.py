"""Ledger entries: the journal lines behind one chart account.

The statements show totals per account. This shows what makes up one of those
totals: each journal entry line that hit the account in a date range, with its
debit or credit. It is a read; nothing here writes to the ledger.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .client import AdoptError
from .core import READ, AdoptTools, tool_errors
from .tools_books import EntityId, Full, WorkstreamId

Day = Annotated[str, Field(description="Date as YYYY-MM-DD.")]


def is_uuid(value: str) -> bool:
    try:
        return str(UUID(value)) == value.lower()
    except ValueError:
        return False


def check_range(date_from: str, date_to: str) -> None:
    days = []
    for name, value in (("date_from", date_from), ("date_to", date_to)):
        try:
            days.append(date.fromisoformat(value))
            if days[-1].isoformat() != value:  # fromisoformat also reads 20261201 and 2026-W50-1
                raise ValueError
        except ValueError:
            raise AdoptError(f"{name} {value!r} is not a real date. Use YYYY-MM-DD.") from None
    if days[1] < days[0]:
        raise AdoptError("date_to must not be before date_from.")


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    @mcp.tool(annotations=READ)
    @tool_errors
    async def books_list_ledger_entries(
        account_id: Annotated[str, Field(min_length=1, description="The chart account's id, a UUID: the account_id on a line of books_get_balance_sheet or books_get_income_statement for the same entity. Not the account code, and not a bank account's id.")],
        date_from: Day,
        date_to: Day,
        entity_id: EntityId = None,
        limit: Annotated[int, Field(ge=1, le=200, description="Entries per page, 1 to 200.")] = 50,
        offset: Annotated[int, Field(ge=0, description="Entries to skip, for paging.")] = 0,
        workstream_id: WorkstreamId = None,
        full: Full = False,
    ) -> dict:
        """One chart account's journal entries in a date range, newest first:
        the detail behind a figure on a financial statement. Works for one
        account at a time; page with limit and offset (total is the full count).

        To match a balance sheet figure, start before the books began (for
        example 2000-01-01) and end on its as_of date; for an income statement
        use the same dates. For books kept on the Adopt ledger, lines that came
        from bank transactions are left out here, so the sum can differ from
        the statement: read those with books_list_transactions. An account id
        that is not in this entity's chart returns an empty list, not an error.
        currency reads USD when the source gave none, so check the entity's
        currency in books_list_entities before relying on it."""
        ws = await ctx.workstream(workstream_id)
        entity = await ctx.resolve_entity(entity_id, workstream_id)
        check_range(date_from, date_to)
        try:
            return await ctx.client.get(
                ctx.path(ws, "ledger/entries"), entity_id=entity,
                account_id=account_id, date_from=date_from, date_to=date_to, limit=limit, offset=offset,
            )
        except AdoptError as exc:
            if exc.status == 422 and not is_uuid(account_id):  # the API answers with a bare pattern
                raise AdoptError(
                    f"account_id {account_id!r} is not a chart account id. It is not the account's code or name: take "
                    "account_id from a line of books_get_balance_sheet or books_get_income_statement for the same entity.",
                    exc.status,
                ) from exc
            raise
