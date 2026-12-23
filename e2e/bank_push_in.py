"""Bank data push-in, end to end: add an account with no feed, push lines into
it, and prove that re-sending never doubles them. See README.md for the setup."""
from __future__ import annotations

import asyncio
import sys
import time
import uuid
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from harness import ENTITY_LEDGER, call, connect, finish, note, record

STAMP = time.strftime("%Y%m%d-%H%M%S")
ACCOUNT = f"E2E push-in {STAMP}"
START = date.today() - timedelta(days=9)
ACCOUNT_ARGS = {"name": ACCOUNT, "type": "depository", "currency": "BRL", "entity_id": ENTITY_LEDGER}


def line(n: int, day: int, amount: str) -> dict:
    return {"posted_date": (START + timedelta(days=day)).isoformat(), "amount": amount,
            "description": f"E2E push-in {STAMP} line {n}"}


BATCH = [line(1, 0, "1500.00"), line(2, 0, "-250.50"), line(3, 3, "-19.90"), line(4, 6, "0.01"), line(5, 8, "-1000.00")]
NEW = [line(6, 2, "-75.25"), line(7, 7, "320.00")]
TWIN = line(8, 5, "-12.34")


def as_key(row: dict) -> tuple:
    return (str(row["posted_date"])[:10], Decimal(str(row["amount"])), row["description"])


async def accounts(client) -> list[dict]:
    out = await call(client, "books_list_bank_accounts", entity_id=ENTITY_LEDGER)
    rows = next((v for v in out.values() if isinstance(v, list)), None)
    if rows is None:
        raise SystemExit(f"Could not list bank accounts: {out}")
    return [r for r in rows if r.get("name") == ACCOUNT]


async def in_books(client, account: str | None = None) -> list[dict]:
    """This run's lines, in one account or (to catch strays) the whole entity."""
    out = await call(client, "books_list_transactions", entity_id=ENTITY_LEDGER, account_id=account,
                     date_from=START.isoformat(), date_to=date.today().isoformat(), limit=200, full=True,
                     **({} if account else {"q": STAMP}))
    if "transactions" not in out:
        raise SystemExit(f"Could not list transactions: {out}")
    return out["transactions"]


async def push(client, account: str, lines: list[dict], **extra) -> dict:
    return await call(client, "books_add_bank_lines", bank_account_id=account, currency="BRL",
                      entity_id=ENTITY_LEDGER, lines=lines, **extra)


def counts(out: dict) -> tuple:
    return (out.get("added_count"), out.get("skipped_count"), out.get("failed_count"))


async def expect(client, label: str, account: str, out: dict, want: tuple, sent: list[dict]) -> None:
    record(counts(out) == want, f"{label}: added/skipped/failed {counts(out)}, wanted {want}"
           + (f" ({out['_error'][:300]})" if "_error" in out else ""))
    rows = await in_books(client, account)
    record(Counter(map(as_key, rows)) == Counter(map(as_key, sent)),
           f"{label}: the account holds {len(rows)} lines, exactly the {len(sent)} expected")


async def main() -> int:
    if not ENTITY_LEDGER:
        raise SystemExit("Set ADOPT_E2E_ENTITY_LEDGER.")

    async with connect(writes=False) as client:
        out = await call(client, "books_add_bank_account", **ACCOUNT_ARGS)
        record("Writes are off" in out.get("_error", ""), "a: add account is refused with writes off")
        out = await push(client, str(uuid.uuid4()), BATCH)
        record("Writes are off" in out.get("_error", ""), "a: add lines is refused with writes off")
        record(not await accounts(client) and not await in_books(client), "a: no account and no line was created")

    async with connect(writes=True) as client:
        out = await call(client, "books_add_bank_account", **ACCOUNT_ARGS)
        account = out.get("id") or (out.get("bank_account") or {}).get("id")
        if not record(bool(account), f"b: account added, id {str(account)[:8]}"):
            note(f"b: answer was {out}")
            return finish()
        found = await accounts(client)
        record(len(found) == 1 and found[0].get("id") == account and found[0].get("currency") == "BRL",
               f"b: listed {len(found)} time(s), currency {found[0].get('currency') if found else None}")
        again = await call(client, "books_add_bank_account", **ACCOUNT_ARGS)
        note(f"b: adding the same account again answers: {str(again)[:300]}")
        found = await accounts(client)
        record("_error" in again and len(found) == 1, f"b: the same account again is refused, {len(found)} listed")

        sent = list(BATCH)
        out = await push(client, account, BATCH)
        await expect(client, "c: first batch", account, out, (5, 0, 0), sent)
        rows = await in_books(client, account)
        record(bool(rows) and all(r.get("currency") == "BRL" for r in rows), "c: every line is in BRL")
        record({a["transaction_id"] for a in out.get("added", [])} == {r["id"] for r in rows},
               "c: the returned transaction ids are the ones in the books")

        out = await push(client, account, BATCH)
        await expect(client, "d: same batch again", account, out, (0, 5, 0), sent)

        out = await push(client, account, [BATCH[0], NEW[0], BATCH[4], NEW[1]])
        sent += NEW
        await expect(client, "e: two old, two new", account, out, (2, 2, 0), sent)
        record([a["index"] for a in out.get("added", [])] == [1, 3], "e: the new ones (positions 1 and 3) were added")

        out = await push(client, account, [TWIN, TWIN])
        sent += [TWIN, TWIN]
        await expect(client, "f: two identical new lines", account, out, (2, 0, 0), sent)
        out = await push(client, account, [TWIN, TWIN])
        await expect(client, "f: the identical pair again", account, out, (0, 2, 0), sent)

        out = await push(client, account, [BATCH[2]], skip_duplicates=False)
        sent += [BATCH[2]]
        await expect(client, "g: guard off, old line", account, out, (1, 0, 0), sent)

        for guard in (True, False):
            out = await call(client, "books_add_bank_lines", bank_account_id=account, currency="USD",
                             entity_id=ENTITY_LEDGER, lines=[line(10, 1, "-5.00")], skip_duplicates=guard)
            record("account is in BRL" in out.get("_error", ""), f"g2: a USD line to a BRL account is refused, guard {guard}")
        record(len(await in_books(client, account)) == len(sent), "g2: no line was added")

        ghost = line(9, 4, "-1.00")
        out = await push(client, str(uuid.uuid4()), [ghost])
        record(counts(out) == (0, 0, 1) and bool(out["failed"][0].get("reason")),
               f"h: unknown account, added/skipped/failed {counts(out)}: {str(out.get('failed') or out)[:300]}")
        record(not [r for r in await in_books(client) if r["description"] == ghost["description"]],
               "h: the refused line is nowhere in the entity's books")

        out = await push(client, account, list(reversed(BATCH + NEW)))
        await expect(client, "i: every line again, newest first, over 9 days", account, out, (0, 7, 0), sent)
    return finish()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
