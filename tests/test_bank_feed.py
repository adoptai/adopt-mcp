"""Bank data push-in: add a bank account, add bank lines, never add the same line twice."""
import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"
LINES = [
    {"posted_date": "2026-12-01", "amount": "1500.00", "description": "Customer payment"},
    {"posted_date": "2026-12-03", "amount": "-250.50", "description": "Office rent", "merchant_name": "Landlord"},
]


@pytest.fixture
def writer(api):
    api.get(f"{B}/bank-accounts").respond(200, json={"accounts": [{"id": "acct-1", "currency": "BRL"}]})
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


async def test_add_bank_account_sends_the_account(writer, api):
    route = api.post(f"{B}/bank-accounts").respond(200, json={"id": "acct-1", "name": "Main"})
    out = await call(writer, "books_add_bank_account", {"name": "Main", "type": "depository", "currency": "brl",
                                                         "institution_name": "Bank"})
    assert out["id"] == "acct-1"
    assert json.loads(route.calls.last.request.content) == {
        "entity_id": ENTITY, "name": "Main", "type": "depository", "currency": "BRL", "institution_name": "Bank"}


async def test_add_bank_lines_sends_one_call_per_line(writer, api):
    api.get(f"{B}/transactions").respond(200, json={"transactions": [], "total": 0})
    route = api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t-new"})
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES})
    assert out["added_count"] == 2 and out["skipped_count"] == 0 and out["failed_count"] == 0
    sent = [json.loads(c.request.content) for c in route.calls]
    assert sent[0] == {"entity_id": ENTITY, "posted_date": "2026-12-01", "amount": "1500.00",
                       "description": "Customer payment", "currency": "BRL", "account_id": "acct-1"}
    assert sent[1]["merchant_name"] == "Landlord" and sent[1]["amount"] == "-250.50"


async def test_lines_already_in_the_books_are_skipped(writer, api):
    existing = api.get(f"{B}/transactions").respond(200, json={"total": 1, "transactions": [
        {"id": "t-old", "posted_date": "2026-12-01", "amount": "1500.0", "description": "Customer payment "}]})
    route = api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t-new"})
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES})
    assert out["added_count"] == 1 and out["skipped_count"] == 1
    assert out["skipped"][0]["index"] == 0
    assert route.call_count == 1
    params = existing.calls.last.request.url.params
    assert params["account_id"] == "acct-1" and params["date_from"] == "2026-12-01" and params["date_to"] == "2026-12-03"


async def test_two_identical_lines_in_one_batch_both_go_in(writer, api):
    api.get(f"{B}/transactions").respond(200, json={"transactions": [], "total": 0})
    route = api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t"})
    twice = [LINES[0], LINES[0]]
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": twice})
    assert out["added_count"] == 2 and route.call_count == 2


async def test_duplicate_check_can_be_turned_off(writer, api):
    look = api.get(f"{B}/transactions")
    route = api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t"})
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES,
                                                       "skip_duplicates": False})
    assert out["added_count"] == 2 and not look.called and route.call_count == 2


async def test_a_refused_line_does_not_stop_the_rest(writer, api):
    api.get(f"{B}/transactions").respond(200, json={"transactions": [], "total": 0})
    api.post(f"{B}/transactions/manual").mock(side_effect=[
        httpx.Response(400, json={"detail": "Choose the bank account it moved through."}),
        httpx.Response(200, json={"inserted": 1, "transaction_id": "t2"}),
    ])
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES})
    assert out["added_count"] == 1 and out["failed_count"] == 1
    assert "Choose the bank account" in out["failed"][0]["reason"]


async def test_bad_amount_is_refused_before_any_call(writer, api):
    route = api.post(f"{B}/transactions/manual")
    with pytest.raises(ToolError):
        await writer.call_tool("books_add_bank_lines", {"bank_account_id": "a", "currency": "BRL",
                                                        "lines": [{"posted_date": "2026-12-01", "amount": "1,500", "description": "x"}]})
    assert not route.called


async def test_lines_in_another_currency_than_the_account_are_refused(writer, api):
    # Adopt would record them in the account's currency without saying so.
    route = api.post(f"{B}/transactions/manual")
    with pytest.raises(ToolError, match="account is in BRL and the lines are in USD"):
        await writer.call_tool("books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "usd", "lines": LINES,
                                                        "skip_duplicates": False})
    assert not route.called


async def test_a_line_confirmed_as_a_copy_is_still_already_sent(writer, api):
    # The plain list hides it; only the excluded queue shows it.
    row = {"id": "t-copy", "posted_date": "2026-12-01", "amount": "1500.00", "description": "Customer payment"}
    api.get(f"{B}/transactions").mock(side_effect=lambda request: httpx.Response(
        200, json={"transactions": [row] if request.url.params.get("queue") == "excluded" else []}))
    route = api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t"})
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES})
    assert [s["index"] for s in out["skipped"]] == [0] and route.call_count == 1


async def test_a_row_in_both_lists_counts_once(writer, api):
    row = {"id": "t-1", "posted_date": "2026-12-01", "amount": "1500.00", "description": "Customer payment"}
    api.get(f"{B}/transactions").respond(200, json={"transactions": [row]})
    api.post(f"{B}/transactions/manual").respond(200, json={"inserted": 1, "transaction_id": "t"})
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL",
                                                       "lines": [LINES[0], LINES[0]]})
    assert out["skipped_count"] == 1 and out["added_count"] == 1


async def test_too_many_existing_lines_to_check_adds_nothing(writer, api):
    def page(request):
        start = int(request.url.params.get("offset", 0))
        return httpx.Response(200, json={"transactions": [
            {"id": f"t-{n}", "posted_date": "2026-12-01", "amount": "1.00", "description": "x"}
            for n in range(start, start + 200)]})
    api.get(f"{B}/transactions").mock(side_effect=page)
    route = api.post(f"{B}/transactions/manual")
    with pytest.raises(ToolError, match="Send fewer days"):
        await writer.call_tool("books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL", "lines": LINES})
    assert not route.called


async def test_a_lost_connection_still_reports_what_went_in(writer, api):
    api.get(f"{B}/transactions").respond(200, json={"transactions": []})
    route = api.post(f"{B}/transactions/manual").mock(side_effect=[
        httpx.Response(200, json={"inserted": 1, "transaction_id": "t1"}), httpx.ReadTimeout("slow")])
    out = await call(writer, "books_add_bank_lines", {"bank_account_id": "acct-1", "currency": "BRL",
                                                       "lines": [*LINES, LINES[1]]})
    assert out["added"] == [{"index": 0, "transaction_id": "t1"}] and route.call_count == 2
    assert [f["index"] for f in out["failed"]] == [1, 2]
    assert "may or may not" in out["failed"][0]["reason"] and "Not sent" in out["failed"][1]["reason"]
