import json

import httpx

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp import tools_ledger
from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

BASE = f"/v1/org/books/{WS}/ledger/projections"


@pytest.fixture
def writer(api):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


@pytest.fixture(autouse=True)
def fast_poll(monkeypatch):
    monkeypatch.setattr(tools_ledger, "POLL_S", 0)


async def test_list_and_get_runs(server, api):
    listed = api.get(BASE).respond(200, json={"runs": [{"run_id": "r1", "status": "succeeded"}]})
    got = api.get(f"{BASE}/r1").respond(200, json={"run_id": "r1", "status": "succeeded", "report": {"ties_out": True}})
    assert (await call(server, "books_list_ledger_runs"))["runs"][0]["run_id"] == "r1"
    assert listed.calls.last.request.url.params["entity_id"] == ENTITY
    assert (await call(server, "books_get_ledger_run", {"run_id": "r1"}))["report"]["ties_out"] is True
    assert got.called


async def test_update_ledger_is_gated(server, api):
    start = api.post(BASE)
    with pytest.raises(ToolError, match="Writes are off"):
        await call(server, "books_update_ledger")
    assert not start.called


async def test_update_ledger_starts_and_waits_for_the_report(writer, api):
    start = api.post(BASE).respond(202, json={"run_id": "r9", "status": "running", "entity_id": ENTITY})
    api.get(f"{BASE}/r9").mock(side_effect=[
        httpx.Response(200, json={"run_id": "r9", "status": "running"}),
        httpx.Response(200, json={"run_id": "r9", "status": "succeeded",
                                                "report": {"ties_out": True, "complete": True}}),
    ])
    out = await call(writer, "books_update_ledger", {"months": ["2026-11"]})
    assert json.loads(start.calls.last.request.content) == {"entity_id": ENTITY, "months": ["2026-11"]}
    assert out["status"] == "succeeded" and out["report"]["complete"] is True


async def test_update_ledger_without_waiting(writer, api):
    api.post(BASE).respond(202, json={"run_id": "r9", "status": "running"})
    out = await call(writer, "books_update_ledger", {"wait_seconds": 0})
    assert out == {"run_id": "r9", "status": "running"}


async def test_update_ledger_passes_on_a_refusal(writer, api):
    api.post(BASE).respond(409, json={"detail": "A ledger update is already running for this entity."})
    with pytest.raises(ToolError, match="already running"):
        await call(writer, "books_update_ledger")
