"""Every read tool hits the right endpoint with the right query, and only GETs."""
import httpx
import pytest

from adopt_mcp import tools_fino
from adopt_mcp.server import build_server
from adopt_mcp.config import Settings

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"

CASES = [
    ("books_get_overview", {"month": "2026-11"}, f"{B}/overview", {"month": "2026-11", "entity_id": ENTITY}),
    ("books_list_entities", {}, f"{B}/entities", {"heal": "false"}),
    ("books_list_transactions", {"status": "proposed", "q": "aws", "needs_category": True, "limit": 10},
     f"{B}/transactions", {"status": "proposed", "q": "aws", "needs_category": "true", "limit": "10", "offset": "0", "entity_id": ENTITY}),
    ("books_list_transactions", {"queue": "to_confirm", "limit": 5}, f"{B}/transactions",
     {"queue": "to_confirm", "limit": "5", "offset": "0", "entity_id": ENTITY}),
    ("books_get_transaction_activity", {}, f"{B}/transactions/activity", {"entity_id": ENTITY}),
    ("books_get_balance_sheet", {"as_of": "2026-11-30"}, f"{B}/financials/balance-sheet", {"as_of": "2026-11-30", "entity_id": ENTITY}),
    ("books_get_income_statement", {"fiscal_ytd": True}, f"{B}/financials/income-statement", {"period": "fiscal_ytd", "entity_id": ENTITY}),
    ("books_get_cash_flow", {"date_from": "2026-01-01", "date_to": "2026-11-30"}, f"{B}/financials/cash-flow",
     {"date_from": "2026-01-01", "date_to": "2026-11-30", "entity_id": ENTITY}),
    ("books_get_ledger_readiness", {}, f"{B}/ledger/readiness", {"entity_id": ENTITY}),
    ("books_list_bank_accounts", {}, f"{B}/bank-accounts", {"entity_id": ENTITY}),
    ("ar_get_overview", {}, f"{B}/ar/overview", {"entity_id": ENTITY}),
    ("ar_get_summary", {"period": "2026-11"}, f"{B}/ar/summary", {"entity_id": ENTITY, "period": "2026-11"}),
    ("ar_list_invoices", {"bucket": "overdue"}, f"{B}/ar/invoices", {"bucket": "overdue", "limit": "20", "offset": "0", "entity_id": ENTITY}),
    ("ar_list_customers", {"q": "paulsen"}, f"{B}/ar/customers", {"q": "paulsen", "limit": "20", "offset": "0", "entity_id": ENTITY}),
    ("ar_list_unapplied_cash", {}, f"{B}/ar/cash/unapplied", {"entity_id": ENTITY}),
    ("ap_get_overview", {}, f"{B}/ap/overview", {"entity_id": ENTITY}),
    ("ap_list_bills", {"bucket": "overdue"}, f"{B}/ap/bills", {"bucket": "overdue", "limit": "20", "offset": "0", "entity_id": ENTITY}),
    ("ap_list_vendors", {}, f"{B}/ap/vendors", {"limit": "20", "offset": "0", "entity_id": ENTITY}),
    ("close_get_profile", {}, f"{B}/close/profile", {"entity_id": ENTITY}),
    ("close_list_periods", {}, f"{B}/close/periods", {"entity_id": ENTITY}),
    ("close_get_overview", {"period": "2026-11"}, f"{B}/close/overview", {"period": "2026-11", "entity_id": ENTITY}),
    ("close_get_summary", {"period": "2026-11"}, f"{B}/close/summary", {"period": "2026-11", "entity_id": ENTITY}),
    ("close_list_tasks", {"run_id": "run-1"}, f"{B}/close/tasks", {"run_id": "run-1", "entity_id": ENTITY}),
    ("close_list_reconciliations", {"run_id": "run-1"}, f"{B}/close/recons", {"run_id": "run-1", "entity_id": ENTITY}),
]


@pytest.mark.parametrize("tool,args,path,query", CASES, ids=[c[0] for c in CASES])
async def test_read_tool_calls_endpoint(server, api, tool, args, path, query):
    route = api.get(path).respond(200, json={"ok": True, "tool": tool})
    out = await call(server, tool, args)
    assert route.called, f"{tool} did not call {path}"
    sent = dict(route.calls.last.request.url.params)
    assert sent == query
    assert out.get("ok") is True or "ok" in str(out)


async def test_data_sources_reads_both_lists(server, api):
    a = api.get("/v1/org/books/data-sources").respond(200, json=[{"kind": "upload"}])
    b = api.get("/v1/books/connections").respond(200, json=[{"provider": "qbo"}])
    out = await call(server, "books_list_data_sources")
    assert a.calls.last.request.url.params["workstream_id"] == WS
    assert b.calls.last.request.url.params["workstream_id"] == WS
    assert out["connections"] == [{"provider": "qbo"}]


async def test_read_tools_never_write(server, api):
    writes = api.route(method__in=["POST", "PUT", "PATCH", "DELETE"], path__startswith="/v1/org/books")
    api.get(path__startswith="/v1/").respond(200, json={})
    for tool, args, *_ in CASES:
        await call(server, tool, args)
    assert not writes.called


async def test_workstream_resolves_from_client(api):
    server = build_server(Settings(api_url=API, client_id="c", secret="s"))
    api.get("/v1/org/books/client").respond(200, json={"workstream": {"id": "ws-auto"}, "multiple": False})
    api.get("/v1/org/books/ws-auto/entities").respond(200, json={"entities": [{"id": "only-one", "name": "Acme Inc"}]})
    route = api.get("/v1/org/books/ws-auto/overview").respond(200, json={"ok": True})
    await call(server, "books_get_overview")
    assert route.calls.last.request.url.params["entity_id"] == "only-one"


async def test_several_workstreams_ask_for_one(api):
    server = build_server(Settings(api_url=API, client_id="c", secret="s"))
    api.get("/v1/org/books/client").respond(
        200, json={"workstream": None, "multiple": True, "workstreams": [{"id": "a", "name": "Acme"}, {"id": "b", "name": "Beta"}]}
    )
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="Acme \\(a\\)"):
        await server.call_tool("books_get_overview", {})


async def test_fino_ask_waits_and_returns_answer(server, api, monkeypatch):
    monkeypatch.setattr(tools_fino, "POLL_S", 0)
    start = api.post("/v1/end-user/agent-harness/turns").respond(200, json={"turn_id": "t-1", "conversation_id": "c-1"})
    status = api.get("/v1/end-user/agent-harness/turns/t-1/status")
    status.side_effect = [
        httpx.Response(200, json={"status": "RUNNING", "terminal": False}),
        httpx.Response(200, json={"status": "COMPLETED", "terminal": True}),
    ]
    api.get("/v1/end-user/agent-harness/conversations/c-1/transcript").respond(200, json={"events": [
        {"turn_id": "t-1", "role": "user", "content": "q"},
        {"turn_id": "t-1", "role": "assistant", "content": [{"type": "text", "text": "Cash is $12,000."}]},
    ]})
    out = await call(server, "fino_ask", {"question": "How much cash?"})
    body = __import__("json").loads(start.calls.last.request.content)
    assert body["user_message"] == "How much cash?" and body["surface"] == "books" and body["workstream_id"] == WS
    assert out["done"] is True and out["answer"] == "Cash is $12,000."


async def test_fino_ask_returns_ids_when_still_working(server, api, monkeypatch):
    monkeypatch.setattr(tools_fino, "POLL_S", 0)
    api.post("/v1/end-user/agent-harness/turns").respond(200, json={"turn_id": "t-2", "conversation_id": "c-2"})
    out = await call(server, "fino_ask", {"question": "Forecast", "wait_seconds": 0})
    assert out == {"conversation_id": "c-2", "turn_id": "t-2", "done": False}


def test_extract_answer_shapes():
    ev = {"events": [{"type": "assistant_message", "payload": {"text": "A"}}, {"role": "assistant", "content": "B"}]}
    assert tools_fino.extract_answer(ev) == "B"
    assert tools_fino.extract_answer({"events": []}) is None
    live = [{"kind": "message_stop"}, {"kind": "final", "body": "You have **20 open AR invoices**.", "body_kind": "prose"}]
    assert tools_fino.extract_answer(live) == "You have **20 open AR invoices**."
    assert tools_fino.extract_answer({"events": live + [{"role": "assistant", "content": "x"}]}) == "You have **20 open AR invoices**."


async def test_results_are_compact_unless_full(server, api):
    row = {"id": "i-1", "amount_total": "10.00", "raw": "{...}", "metadata": {"a": 1}, "terms": None, "tags": []}
    api.get(f"{B}/ar/invoices").respond(200, json={"rows": [row], "total": 1})
    out = await call(server, "ar_list_invoices")
    assert out["rows"] == [{"id": "i-1", "amount_total": "10.00"}]
    out = await call(server, "ar_list_invoices", {"full": True})
    assert out["rows"][0]["raw"] == "{...}" and "terms" in out["rows"][0]


async def test_close_profile_leaves_out_checklist(server, api):
    api.get(f"{B}/close/profile").respond(200, json={"viewer": {"role": "admin"}, "bundle": {"items": [1, 2]}})
    out = await call(server, "close_get_profile")
    assert "bundle" not in out and out["checklist"].startswith("omitted")
    out = await call(server, "close_get_profile", {"include_checklist": True})
    assert out["bundle"] == {"items": [1, 2]}


async def test_transactions_fill_missing_date_end(server, api):
    from datetime import date
    route = api.get(f"{B}/transactions").respond(200, json={"transactions": []})
    await call(server, "books_list_transactions", {"date_from": "2000-01-01"})
    assert route.calls.last.request.url.params["date_to"] == date.today().isoformat()


def test_compact_keeps_a_top_level_empty_list():
    from adopt_mcp.core import compact
    assert compact({"runs": [], "note": None}) == {"runs": []}
    assert compact({"rows": [{"tags": [], "id": "r1", "raw": {"x": 1}}]}) == {"rows": [{"id": "r1"}]}
