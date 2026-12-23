"""Routines: questions Fino re-asks on a schedule."""
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

R = "/v1/routines"


@pytest.fixture
def writer(api):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


async def test_reads(server, api):
    api.get(f"{R}/enabled").respond(200, json={"enabled": True})
    listing = api.get(R).respond(200, json={"routines": [{"id": "r1", "name": "Weekly AR"}]})
    api.get(f"{R}/r1").respond(200, json={"id": "r1", "cron_expr": "0 9 * * 1"})
    runs = api.get(f"{R}/r1/runs").respond(200, json={"runs": [{"id": "run1", "status": "done", "conversation_id": "c1"}], "next": None})
    assert (await call(server, "fino_routines_status"))["enabled"] is True
    assert (await call(server, "fino_list_routines"))["routines"][0]["id"] == "r1"
    assert listing.calls.last.request.url.params["workstream_id"] == WS
    assert (await call(server, "fino_get_routine", {"routine_id": "r1"}))["cron_expr"] == "0 9 * * 1"
    assert (await call(server, "fino_list_routine_runs", {"routine_id": "r1", "limit": 5}))["runs"][0]["status"] == "done"
    assert runs.calls.last.request.url.params["limit"] == "5"


async def test_create_sends_the_schedule(writer, api):
    route = api.post(R).respond(200, json={"id": "r1"})
    out = await call(writer, "fino_create_routine", {"name": "Weekly AR", "prompt": "List overdue invoices.",
                                                     "cron_expr": "0 9 * * 1", "timezone": "America/Sao_Paulo"})
    assert out["id"] == "r1"
    assert json.loads(route.calls.last.request.content) == {
        "workstream_id": WS, "name": "Weekly AR", "prompt": "List overdue invoices.",
        "cron_expr": "0 9 * * 1", "timezone": "America/Sao_Paulo", "surface": "books"}


async def test_update_sends_only_what_changed(writer, api):
    route = api.patch(f"{R}/r1").respond(200, json={"id": "r1", "cron_expr": "0 8 * * *"})
    await call(writer, "fino_update_routine", {"routine_id": "r1", "cron_expr": "0 8 * * *"})
    assert json.loads(route.calls.last.request.content) == {"cron_expr": "0 8 * * *"}


async def test_update_with_nothing_to_change_is_refused(writer, api):
    route = api.patch(f"{R}/r1")
    with pytest.raises(ToolError, match="Nothing to change"):
        await call(writer, "fino_update_routine", {"routine_id": "r1"})
    assert not route.called


@pytest.mark.parametrize("tool,method,path", [
    ("fino_pause_routine", "POST", f"{R}/r1/pause"),
    ("fino_resume_routine", "POST", f"{R}/r1/resume"),
    ("fino_run_routine_now", "POST", f"{R}/r1/run"),
    ("fino_delete_routine", "DELETE", f"{R}/r1"),
])
async def test_actions_hit_the_right_route(writer, api, tool, method, path):
    route = api.request(method, path).respond(200, json={"ok": True})
    assert await call(writer, tool, {"routine_id": "r1"}) == {"ok": True}
    assert route.called


async def test_routines_switched_off_is_passed_on(writer, api):
    api.post(R).respond(404, json={"detail": "routines are not enabled for this organisation"})
    with pytest.raises(ToolError, match="not enabled"):
        await call(writer, "fino_create_routine", {"name": "n", "prompt": "p", "cron_expr": "0 9 * * 1"})


async def test_bad_cron_is_refused_before_any_call(writer, api):
    route = api.post(R)
    with pytest.raises(ToolError):
        await writer.call_tool("fino_create_routine", {"name": "n", "prompt": "p", "cron_expr": "every monday"})
    assert not route.called


async def test_delete_is_marked_destructive(server):
    hints = {t.name: t.annotations.destructive_hint for t in await server.list_tools() if t.name.startswith("fino_")}
    assert hints["fino_delete_routine"] is True and hints["fino_pause_routine"] is False


@pytest.mark.parametrize("field,size", [("name", 121), ("prompt", 4001)])
async def test_text_longer_than_adopt_accepts_is_refused_before_any_call(writer, api, field, size):
    route = api.post(R)
    args = {"name": "n", "prompt": "p", "cron_expr": "0 9 * * 1", field: "x" * size}
    with pytest.raises(ToolError):
        await writer.call_tool("fino_create_routine", args)
    assert not route.called


@pytest.mark.parametrize("routine_id", ["r1/run", "../routines", "r1?x=1", ""])
async def test_an_id_that_would_change_the_route_is_refused(writer, api, routine_id):
    with pytest.raises(ToolError):
        await writer.call_tool("fino_delete_routine", {"routine_id": routine_id})
    assert not [c for c in api.calls if c.request.method == "DELETE"]


async def test_descriptions_match_what_adopt_answers(server):
    tools = {t.name: t for t in await server.list_tools()}
    for status in ("running", "done", "failed", "skipped", "stopped"):
        assert status in tools["fino_list_routine_runs"].description
    cron = tools["fino_create_routine"].input_schema["properties"]["cron_expr"]["description"]
    assert "0 9 * * 1-5" in cron and "1 to 28" in cron
