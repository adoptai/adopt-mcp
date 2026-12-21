"""Write tools refuse when writes are off, and send the right body when on."""
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"

WRITES = [
    ("books_set_category", {"transaction_ids": ["t1"], "classification_group": "software"},
     f"{B}/transactions/set-category", {"transaction_ids": ["t1"], "classification_group": "software", "learn": False}),
    ("books_confirm_transactions", {"transaction_ids": ["t1", "t2"]},
     f"{B}/transactions/confirm", {"transaction_ids": ["t1", "t2"], "learn": False}),
    ("ar_record_promise", {"invoice_id": "i1", "promised_on": "2026-12-31", "amount": 100.0},
     f"{B}/ar/invoices/i1/promise", {"promised_on": "2026-12-31", "amount": 100.0}),
    ("ar_mark_disputed", {"invoice_id": "i1", "reason": "Wrong quantity"}, f"{B}/ar/invoices/i1/dispute", {"reason": "Wrong quantity"}),
    ("ar_resolve_dispute", {"invoice_id": "i1", "reason": "Credit issued"}, f"{B}/ar/invoices/i1/resolve-dispute", {"reason": "Credit issued"}),
    ("ar_pause_customer", {"customer_id": "c1", "reason": "In talks"}, f"{B}/ar/customers/c1/pause", {"reason": "In talks"}),
    ("ar_unpause_customer", {"customer_id": "c1", "reason": "Talks done"}, f"{B}/ar/customers/c1/unpause", {"reason": "Talks done"}),
]


@pytest.mark.parametrize("tool,args,path,body", WRITES, ids=[w[0] for w in WRITES])
async def test_write_refused_when_writes_off(server, api, tool, args, path, body):
    route = api.post(path).respond(200, json={})
    with pytest.raises(ToolError, match="Writes are off"):
        await server.call_tool(tool, args)
    assert not route.called


@pytest.mark.parametrize("tool,args,path,body", WRITES, ids=[w[0] for w in WRITES])
async def test_write_sends_body_when_enabled(api, tool, args, path, body):
    server = build_server(Settings(api_url=API, client_id="c", secret="s", workstream_id=WS, entity_id=ENTITY, allow_writes=True))
    route = api.post(path).respond(200, json={"ok": True})
    await call(server, tool, args)
    assert json.loads(route.calls.last.request.content) == body


async def test_categories_read(server, api):
    route = api.get("/v1/org/books/mcc-taxonomy").respond(200, json=[{"group": "software"}])
    out = await call(server, "books_list_categories")
    assert route.called and out == {"categories": [{"group": "software"}]}
