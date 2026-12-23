"""Bank data push-in: add bank accounts and bank lines that no bank feed brings in.

For banks Adopt cannot connect to directly. An outside system (or a person)
passes the account and its lines through these tools, and the lines then sit
in Transactions like any other bank line: uncategorized, waiting for review.

Adopt adds a line every time it is sent, so sending the same line twice would
create two. `books_add_bank_lines` therefore checks what is already in the
books for that account and date range and skips lines that are already there.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal, Optional

import httpx
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from .client import AdoptError
from .core import WRITE, AdoptTools, tool_errors
from .tools_books import EntityId, WorkstreamId

PAGE = 200
MAX_EXISTING = 5000

Currency = Annotated[str, Field(pattern=r"^[A-Za-z]{3}$", description="Three-letter currency code, e.g. USD, BRL, KES.")]


class BankLine(BaseModel):
    posted_date: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$", description="The day the bank posted it, YYYY-MM-DD.")]
    amount: Annotated[str, Field(pattern=r"^-?\d{1,13}(\.\d{1,2})?$", description="Money in is positive, money out is negative, e.g. 1500.00 or -250.50.")]
    description: Annotated[str, Field(min_length=1, max_length=500, description="The bank's description of the line.")]
    merchant_name: Annotated[Optional[str], Field(max_length=200, description="Who was paid or who paid, if known.")] = None


def line_key(posted_date: object, amount: object, description: object) -> tuple:
    """What makes two bank lines the same line: day, amount and description."""
    try:
        value = Decimal(str(amount)).normalize()
    except InvalidOperation:
        value = str(amount)
    return (str(posted_date)[:10], value, " ".join(str(description or "").split()).lower())


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    async def existing_lines(ws: str, entity_id: str, bank_account_id: str, date_from: str, date_to: str) -> Counter:
        """How many times each line already appears for this account and range.

        Two reads: the plain list leaves out a line someone confirmed as a copy
        of another, and only the excluded queue shows it. It was still sent."""
        rows_by_id: dict = {}
        for queue in (None, "excluded"):
            offset = 0
            while True:
                page = await ctx.client.get(
                    ctx.path(ws, "transactions"), entity_id=entity_id, account_id=bank_account_id,
                    date_from=date_from, date_to=date_to, queue=queue, limit=PAGE, offset=offset,
                )
                rows = page.get("transactions") or [] if isinstance(page, dict) else []
                for row in rows:
                    rows_by_id[row.get("id")] = row
                offset += len(rows)
                if len(rows) < PAGE:
                    break
                if offset >= MAX_EXISTING:
                    raise AdoptError(
                        f"This account already has {MAX_EXISTING} or more lines between {date_from} and {date_to}, too many "
                        "to check for duplicates, so nothing was added. Send fewer days at a time.")
        return Counter(line_key(r.get("posted_date"), r.get("amount"), r.get("description")) for r in rows_by_id.values())

    async def check_currency(ws: str, entity_id: str, bank_account_id: str, currency: str) -> None:
        """Adopt records a line in its account's currency whatever the line
        says, so a mismatch would change the money without a word."""
        out = await ctx.client.get(ctx.path(ws, "bank-accounts"), entity_id=entity_id)
        accounts = out.get("accounts") or [] if isinstance(out, dict) else []
        for account in accounts:
            if account.get("id") == bank_account_id:
                held = (account.get("currency") or currency).upper()
                if held != currency:
                    raise AdoptError(f"This bank account is in {held} and the lines are in {currency}, so nothing was "
                                     f"added. Send the lines in {held}, or to an account in {currency}.")

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def books_add_bank_account(
        name: Annotated[str, Field(min_length=1, max_length=200, description="What to call the account, e.g. 'Equity Bank KES current'.")],
        type: Annotated[Literal["depository", "credit", "loan", "investment", "brokerage"],
                        Field(description="depository for a current or savings account, credit for a card.")],
        currency: Currency,
        entity_id: EntityId = None,
        mask: Annotated[Optional[str], Field(max_length=8, description="Last digits of the account number, to tell accounts apart.")] = None,
        institution_name: Annotated[Optional[str], Field(max_length=200, description="The bank's name.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Add a bank account that has no bank feed, so its lines can be added
        with books_add_bank_lines. Adopt refuses a duplicate of an account that
        already exists. Returns the account with its id. Requires writes to be
        enabled."""
        ctx.require_writes()
        body: dict = {"entity_id": await ctx.resolve_entity(entity_id, workstream_id), "name": name, "type": type,
                      "currency": currency.upper()}
        if mask:
            body["mask"] = mask
        if institution_name:
            body["institution_name"] = institution_name
        return await ctx.write("bank-accounts", body, workstream_id)

    @mcp.tool(annotations=WRITE)
    @tool_errors
    async def books_add_bank_lines(
        bank_account_id: Annotated[str, Field(min_length=1, description="The account's id, from books_list_bank_accounts or books_add_bank_account.")],
        lines: Annotated[list[BankLine], Field(min_length=1, max_length=200, description="The bank lines to add, up to 200 a call.")],
        currency: Currency,
        skip_duplicates: Annotated[bool, Field(description="Leave out lines already in the books for this account (same day, amount and description). Keep it on when re-sending a range.")] = True,
        entity_id: EntityId = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Add bank lines to an account that has no bank feed. Each line lands
        in Transactions uncategorized, like any bank line. Safe to re-send:
        lines already in the books are skipped unless skip_duplicates is off.
        The currency must be the account's own; otherwise nothing is added.
        Returns what was added, skipped and refused, by position in the list.
        Requires writes to be enabled."""
        ctx.require_writes()
        ws = await ctx.workstream(workstream_id)
        eid = await ctx.resolve_entity(entity_id, workstream_id)
        await check_currency(ws, eid, bank_account_id, currency.upper())
        seen: Counter = Counter()
        if skip_duplicates:
            days = sorted(line.posted_date for line in lines)
            seen = await existing_lines(ws, eid, bank_account_id, days[0], days[-1])

        added, skipped, failed = [], [], []
        for index, line in enumerate(lines):
            key = line_key(line.posted_date, line.amount, line.description)
            if seen[key] > 0:
                seen[key] -= 1
                skipped.append({"index": index, "posted_date": line.posted_date, "amount": line.amount,
                                "reason": "already in the books"})
                continue
            body: dict = {"entity_id": eid, "posted_date": line.posted_date, "amount": line.amount,
                          "description": line.description, "currency": currency.upper(), "account_id": bank_account_id}
            if line.merchant_name:
                body["merchant_name"] = line.merchant_name
            try:
                out = await ctx.client.post(ctx.path(ws, "transactions/manual"), json=body)
            except AdoptError as exc:
                failed.append({"index": index, "posted_date": line.posted_date, "amount": line.amount, "reason": str(exc)})
                continue
            except httpx.HTTPError as exc:
                # No answer: say so and stop, still reporting what did go in.
                failed.append({"index": index, "posted_date": line.posted_date, "amount": line.amount,
                               "reason": f"No answer from Adopt ({exc.__class__.__name__}), so this line may or may not have "
                                         "been added. Send it again with skip_duplicates on."})
                failed += [{"index": n, "posted_date": rest.posted_date, "amount": rest.amount,
                            "reason": "Not sent: the connection failed on an earlier line."}
                           for n, rest in enumerate(lines) if n > index]
                break
            added.append({"index": index, "transaction_id": out.get("transaction_id") if isinstance(out, dict) else None})
        return {"added_count": len(added), "skipped_count": len(skipped), "failed_count": len(failed),
                "added": added, "skipped": skipped, "failed": failed}
