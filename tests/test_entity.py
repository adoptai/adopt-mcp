"""Which entity a tool acts on: the one passed, the saved default for its own
workstream, or the books' only entity. Several and none chosen: refuse, list."""
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"
ONE = {"entities": [{"id": "e-only", "name": "Acme Inc"}]}
TWO = {"entities": [{"id": "e-us", "name": "Acme US"}, {"id": "e-br", "name": "Acme Brasil"}]}


def server_with(api, **extra):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS, **extra))


async def test_the_only_entity_is_used_and_read_once(api):
    server = server_with(api)
    entities = api.get(f"{B}/entities").respond(200, json=ONE)
    summary = api.get(f"{B}/ar/summary").respond(200, json={"ok": True})
    await call(server, "ar_get_summary")
    await call(server, "ar_get_summary")
    assert summary.calls.last.request.url.params["entity_id"] == "e-only"
    assert entities.call_count == 1


async def test_several_entities_and_none_chosen_fails_and_lists_them(api):
    server = server_with(api)
    api.get(f"{B}/entities").respond(200, json=TWO)
    summary = api.get(f"{B}/ar/summary")
    with pytest.raises(ToolError) as err:
        await call(server, "ar_get_summary")
    message = str(err.value)
    assert "2 entities" in message and "Acme US (e-us)" in message and "Acme Brasil (e-br)" in message
    assert not summary.called


async def test_a_passed_entity_wins_and_needs_no_lookup(api):
    server = server_with(api, entity_id=ENTITY)
    entities = api.get(f"{B}/entities")
    summary = api.get(f"{B}/ar/summary").respond(200, json={"ok": True})
    await call(server, "ar_get_summary", {"entity_id": "e-br"})
    assert summary.calls.last.request.url.params["entity_id"] == "e-br"
    assert not entities.called


async def test_the_saved_entity_is_not_used_for_another_workstream(api):
    server = server_with(api, entity_id=ENTITY)
    api.get("/v1/org/books/other-ws/entities").respond(200, json=ONE)
    summary = api.get("/v1/org/books/other-ws/ar/summary").respond(200, json={"ok": True})
    await call(server, "ar_get_summary", {"workstream_id": "other-ws"})
    assert summary.calls.last.request.url.params["entity_id"] == "e-only"


async def test_books_with_no_entity_say_so(api):
    server = server_with(api)
    api.get(f"{B}/entities").respond(200, json={"entities": []})
    with pytest.raises(ToolError, match="no entity yet"):
        await call(server, "ar_get_summary")


async def test_a_write_needs_a_chosen_entity_too(api):
    server = server_with(api, allow_writes=True)
    api.get(f"{B}/entities").respond(200, json=TWO)
    start = api.post(f"{B}/ledger/projections")
    with pytest.raises(ToolError, match="Pass entity_id"):
        await call(server, "books_update_ledger")
    assert not start.called


async def test_a_refused_write_looks_nothing_up(api):
    server = server_with(api)  # writes off, no saved entity
    entities = api.get(f"{B}/entities")
    for tool in ("books_update_ledger", "ar_run_cash_application"):
        with pytest.raises(ToolError, match="Writes are off"):
            await call(server, tool)
    assert not entities.called


async def test_every_entity_tool_sends_an_entity(api):
    """No tool that takes entity_id may reach Adopt without one."""
    server = server_with(api)
    api.get(f"{B}/entities").respond(200, json=ONE)
    api.get(path__startswith="/v1/").respond(200, json={})
    api.post(path__startswith="/v1/org/books").respond(200, json={})
    tools = [t for t in await server.list_tools()
             if "entity_id" in t.input_schema["properties"] and t.annotations.read_only_hint]
    assert len(tools) >= 24
    args = {"close_get_overview": {"period": "2026-11"}, "close_get_summary": {"period": "2026-11"},
            "close_list_tasks": {"run_id": "r1"}, "close_list_reconciliations": {"run_id": "r1"},
            "books_list_ledger_entries": {"account_id": "acct-1", "date_from": "2026-12-01", "date_to": "2026-12-31"}}
    for tool in tools:
        before = len(api.calls)
        await server.call_tool(tool.name, args.get(tool.name, {}))
        sent = [c.request for c in list(api.calls)[before:]
                if c.request.url.path.startswith(B) and not c.request.url.path.endswith("/entities")]
        assert sent, tool.name
        for request in sent:
            assert request.url.params.get("entity_id") == "e-only", f"{tool.name}: {request.url}"
