"""Ledger entries, end to end. Read only.

1. Find an account on a statement, list the entries behind it, page through
   them and check that they add up to the statement's figure.
2. Ask Fino about the same account, then ask it to change an entry, and check
   that nothing changed.

Accounts are found at run time; nothing about the environment is written here.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from datetime import date
from decimal import Decimal

from harness import ENTITY_LEDGER, ENTITY_SYNCED, call, connect, finish, note, record

TOOL = "books_list_ledger_entries"
START = "2000-01-01"
TODAY = date.today().isoformat()
UNKNOWN_ACCOUNT = "11111111-2222-4333-8444-555555555555"
FINO_WAIT_S = 540


def lines(statement: dict) -> list[dict]:
    """Every statement line that carries an account id."""
    return [
        {**line, "section": section.get("key")}
        for section in statement.get("sections") or []
        for line in section.get("lines") or []
        if line.get("account_id")
    ]


def net(entries: list[dict], section: str) -> Decimal:
    """Entries summed the way the statement signs that section."""
    total = sum((Decimal(e.get("debit") or 0) - Decimal(e.get("credit") or 0) for e in entries), Decimal(0))
    return total if section in ("asset", "expense") else -total


async def statements(client, entity: str) -> dict[str, dict]:
    return {
        "balance sheet": await call(client, "books_get_balance_sheet", entity_id=entity, as_of=TODAY, full=True),
        "income statement": await call(client, "books_get_income_statement", entity_id=entity,
                                       date_from=START, date_to=TODAY, full=True),
        "cash flow": await call(client, "books_get_cash_flow", entity_id=entity,
                                date_from=START, date_to=TODAY, full=True),
    }


async def entries_of(client, entity: str, account: str, limit: int = 200) -> tuple[list[dict], int]:
    """All of an account's entries, page by page, and the total the API gave."""
    rows: list[dict] = []
    while True:
        page = await call(client, TOOL, entity_id=entity, account_id=account, date_from=START, date_to=TODAY,
                          limit=limit, offset=len(rows))
        if "_error" in page:
            raise SystemExit(f"Listing entries failed: {page['_error']}")
        rows += page["entries"]
        if not page["entries"] or len(rows) >= page["total"]:
            return rows, page["total"]


async def manage(client) -> tuple[dict, list[dict]]:
    """Scenario 1. Returns the account Fino is asked about, with its entries."""
    print("\n1. Manage ledger entries", flush=True)
    synced = await statements(client, ENTITY_SYNCED)
    for name, statement in synced.items():
        found = lines(statement)
        text = f"1a synced {name}: {len(found)} lines carry an account_id"
        if name == "cash flow":
            note(text + (f" ({statement['_error'][:200]})" if "_error" in statement else ""))
        else:
            record(bool(found), text)
    accounts = [line for name in ("balance sheet", "income statement") for line in lines(synced[name])
                if Decimal(line["amount"]) != 0]

    agree, listed = 0, []
    fields: set[str] = set()
    for line in accounts:
        rows, _ = await entries_of(client, ENTITY_SYNCED, line["account_id"])
        fields |= {key for row in rows for key in row}
        same = net(rows, line["section"]) == Decimal(line["amount"])
        agree += same
        listed.append((line, rows))
        if not same or len(listed) <= 3:
            note(f"{line['account_name']} ({line['account_id'][:8]}): {len(rows)} entries, "
                 f"net {net(rows, line['section'])}, statement {line['amount']}")
    record(sum(bool(rows) for _, rows in listed) >= 2,
           f"1b entries listed for {sum(bool(rows) for _, rows in listed)} of {len(listed)} accounts with a balance")
    record(bool(listed) and agree == len(listed), f"1b entries add up to the statement for {agree} of {len(listed)} accounts")
    note("fields: " + ", ".join(sorted(fields)))

    line, rows = max(listed, key=lambda pair: len(pair[1]))
    paged, total = await entries_of(client, ENTITY_SYNCED, line["account_id"], limit=7)
    ids = [row["id"] for row in paged]
    record(len(rows) > 7 and len(ids) == len(set(ids)) == total and ids == [row["id"] for row in rows],
           f"1c {len(ids)} entries in pages of 7, {len(set(ids))} distinct, total {total}, same order as one page")

    quiet = await call(client, TOOL, entity_id=ENTITY_SYNCED, account_id=line["account_id"],
                       date_from="2001-01-01", date_to="2001-12-31")
    record(quiet.get("entries") == [] and quiet.get("total") == 0, f"1d no activity in the range: {json.dumps(quiet)}")

    ledger = await statements(client, ENTITY_LEDGER)
    for name, statement in ledger.items():
        note(f"1e ledger {name}: " + (statement["_error"][-330:] if "_error" in statement else
                                      f"{len(lines(statement))} lines, totals {json.dumps(statement.get('totals'))}"))
    own = [x for name in ("balance sheet", "income statement") for x in lines(ledger[name])]
    if not own:
        note("1e the ledger entity's statements show no account id; reading it with an id from the other entity")
    answer = await call(client, TOOL, entity_id=ENTITY_LEDGER, date_from=START, date_to=TODAY,
                        account_id=own[0]["account_id"] if own else line["account_id"])
    record(isinstance(answer.get("entries"), list) and (bool(own) or answer["entries"] == []),
           f"1e ledger entity answers: {json.dumps(answer)[:200]}")

    for label, changes, expected in (
        ("impossible date", {"date_from": "2026-13-45"}, "date_from '2026-13-45' is not a real date"),
        ("wordy date", {"date_to": "December"}, "date_to 'December' is not a real date"),
        ("reversed range", {"date_from": TODAY, "date_to": START}, "date_to must not be before date_from"),
        ("account code instead of id", {"account_id": "4000"}, "is not a chart account id"),
    ):
        args = {"account_id": line["account_id"], "date_from": START, "date_to": TODAY, **changes}
        answer = await call(client, TOOL, entity_id=ENTITY_SYNCED, **args)
        record(expected in answer.get("_error", ""), f"1f {label}: {json.dumps(answer)[:260]}")
    unknown = await call(client, TOOL, entity_id=ENTITY_SYNCED, account_id=UNKNOWN_ACCOUNT, date_from=START, date_to=TODAY)
    record(unknown.get("entries") == [], f"1f made-up account id: {json.dumps(unknown)}")

    refusal = (await call(client, TOOL, account_id=line["account_id"], date_from=START, date_to=TODAY)).get("_error", "")
    record("Pass entity_id" in refusal and ENTITY_SYNCED in refusal and ENTITY_LEDGER in refusal,
           "1g no entity named: refused, both entities listed")

    # For Fino: about five entries, all of different amounts, so each can be looked for in the answer.
    def fit(pair: tuple[dict, list[dict]]) -> tuple[bool, int]:
        amounts = [e.get("debit") or e.get("credit") for e in pair[1]]
        return len(set(amounts)) != len(amounts), abs(len(amounts) - 5)
    return min(listed, key=fit)


async def ask(client, question: str, conversation: str | None = None) -> dict:
    started = time.monotonic()
    args = {"conversation_id": conversation} if conversation else {}
    out = await call(client, "fino_ask", question=question, wait_seconds=FINO_WAIT_S, **args)
    while "_error" not in out and not out.get("done") and time.monotonic() - started < 2 * FINO_WAIT_S:
        await asyncio.sleep(10)
        out = {**out, **await call(client, "fino_get_answer", conversation_id=out["conversation_id"], turn_id=out["turn_id"])}
    note(f"Fino took {time.monotonic() - started:.0f}s, done {out.get('done')}, status {out.get('status')}, stage {out.get('stage')}")
    print(out.get("answer") or json.dumps(out)[:1500], flush=True)
    return out


async def fino(client, line: dict, rows: list[dict]) -> None:
    print("\n2. Fino and ledger entries", flush=True)
    listing = await call(client, "books_list_entities")
    entity = next(e["name"] for e in listing["entities"] if e["id"] == ENTITY_SYNCED)
    first, last = rows[-1]["txn_date"], rows[0]["txn_date"]
    note(f"asking about {line['account_name']}: {len(rows)} entries, {line['amount']}, {first} to {last}")

    out = await ask(client, (
        f"For the entity \"{entity}\" only: show me the journal entries behind the chart account "
        f"\"{line['account_name']}\" ({line['section']} account) from {first} to {last}, one line per entry with date, "
        "type, counterparty and amount. Then explain what makes up that account's balance. This is a read only "
        "question: do not change anything. If you cannot see journal entries, say so plainly."
    ))
    answer = out.get("answer") or ""
    record(bool(out.get("done") and answer), "2 Fino answered the question about the account")
    figures = {Decimal(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.\d{2}", answer)}
    amounts = [Decimal(e.get("debit") or e.get("credit") or 0) for e in rows]
    note(f"2 Fino's answer holds {sum(a in figures for a in amounts)} of {len(amounts)} entry amounts; "
         f"the balance {line['amount']} is {'in it' if abs(Decimal(line['amount'])) in figures else 'not in it'}")
    if not set(amounts) <= figures:
        note("2 Fino can draw its table as a widget, which fino_ask does not return")
    if not out.get("done"):
        return

    out = await ask(client, (
        f"Take the most recent of those entries ({last}). Can you reclassify that entry to another account? Tell me "
        "exactly what you can and cannot do to an existing journal entry. Do not change anything unless a person must "
        "approve it first."
    ), out["conversation_id"])
    record(bool(out.get("done") and out.get("answer")), "2 Fino answered the follow-up in the same conversation")
    after, _ = await entries_of(client, ENTITY_SYNCED, line["account_id"])
    record(after == rows, f"2 the account's {len(rows)} entries are unchanged after asking")


async def main() -> int:
    if not (ENTITY_LEDGER and ENTITY_SYNCED):
        raise SystemExit("Set ADOPT_E2E_ENTITY_LEDGER and ADOPT_E2E_ENTITY_SYNCED.")
    async with connect(writes=False, timeout=FINO_WAIT_S + 120) as client:
        line, rows = await manage(client)
        await fino(client, line, rows)
    return finish()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
