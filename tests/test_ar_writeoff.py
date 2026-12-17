import json

import pytest

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call


@pytest.fixture
def writer(api):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


async def test_write_off_sends_the_reason(writer, api):
    route = api.post(f"/v1/org/books/{WS}/ar/invoices/i1/write-off").respond(200, json={"ar_state": "written_off"})
    out = await call(writer, "ar_write_off_invoice", {"invoice_id": "i1", "reason": "Customer went bankrupt"})
    assert out == {"ar_state": "written_off"}
    assert json.loads(route.calls.last.request.content) == {"reason": "Customer went bankrupt"}


async def test_write_off_is_marked_destructive(server):
    tool = next(t for t in await server.list_tools() if t.name == "ar_write_off_invoice")
    assert tool.annotations.destructive_hint is True
