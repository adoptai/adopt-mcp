"""Ledger entries: one chart account's journal lines."""
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from .conftest import ENTITY, WS, call

B = f"/v1/org/books/{WS}"
ACCOUNT = "11111111-2222-4333-8444-555555555555"


async def test_entries_are_read_for_one_account_and_range(server, api):
    route = api.get(f"{B}/ledger/entries").respond(200, json={"entries": [{"id": "e1", "debit": "10.00"}], "total": 1})
    out = await call(server, "books_list_ledger_entries", {"account_id": ACCOUNT, "date_from": "2026-12-01",
                                                           "date_to": "2026-12-31", "limit": 20})
    assert out["entries"][0]["id"] == "e1"
    assert dict(route.calls.last.request.url.params) == {
        "entity_id": ENTITY, "account_id": ACCOUNT, "date_from": "2026-12-01", "date_to": "2026-12-31",
        "limit": "20", "offset": "0"}


async def test_an_empty_account_reads_as_an_empty_list(server, api):
    api.get(f"{B}/ledger/entries").respond(200, json={"entries": [], "total": 0})
    out = await call(server, "books_list_ledger_entries", {"account_id": ACCOUNT, "date_from": "2026-12-01", "date_to": "2026-12-31"})
    assert out["entries"] == []


async def test_dates_are_required_and_checked(server, api):
    route = api.get(f"{B}/ledger/entries")
    with pytest.raises(ToolError):
        await server.call_tool("books_list_ledger_entries", {"account_id": ACCOUNT, "date_from": "December", "date_to": "2026-12-31"})
    assert not route.called


async def test_it_is_a_read_tool(server):
    tool = next(t for t in await server.list_tools() if t.name == "books_list_ledger_entries")
    assert tool.annotations.read_only_hint is True


async def _refusal(server, **changes):
    args = {"account_id": ACCOUNT, "date_from": "2026-12-01", "date_to": "2026-12-31", **changes}
    with pytest.raises(ToolError) as err:
        await server.call_tool("books_list_ledger_entries", args)
    return str(err.value)


@pytest.mark.parametrize("bad", ["2026-13-45", "2026-02-31", "20261201", "2026-W50-1"])
async def test_an_impossible_date_is_named_before_any_call(server, api, bad):
    route = api.get(f"{B}/ledger/entries")
    message = await _refusal(server, date_from=bad)
    assert "date_from" in message and bad in message and "YYYY-MM-DD" in message
    assert not route.called


async def test_a_reversed_range_is_refused(server, api):
    route = api.get(f"{B}/ledger/entries")
    assert "date_to must not be before date_from" in await _refusal(server, date_from="2026-12-31", date_to="2026-12-01")
    assert not route.called


async def test_an_account_code_is_refused_with_where_to_find_the_id(server, api):
    api.get(f"{B}/ledger/entries").respond(422, json={"detail": [{"type": "string_pattern_mismatch", "loc": ["query", "account_id"]}]})
    message = await _refusal(server, account_id="4000")
    assert "'4000'" in message and "books_get_balance_sheet" in message and "pattern" not in message


async def test_other_api_refusals_are_passed_on(server, api):
    api.get(f"{B}/ledger/entries").respond(422, json={"detail": "limit is out of range"})
    assert "limit is out of range" in await _refusal(server)


async def test_the_description_only_names_parameters_the_statements_have(server):
    tools = {t.name: t for t in await server.list_tools()}
    text = str(tools["books_list_ledger_entries"].input_schema["properties"]["account_id"])
    for name in ("books_get_balance_sheet", "books_get_income_statement"):
        assert name in text
        assert "full" not in tools[name].input_schema["properties"]
    assert "full=true" not in text


async def test_the_description_says_what_the_entries_do_not_show(server):
    tool = next(t for t in await server.list_tools() if t.name == "books_list_ledger_entries")
    assert "books_list_transactions" in tool.description
    assert "currency reads USD when the source gave none" in tool.description
