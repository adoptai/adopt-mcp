import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"


@pytest.fixture
def writer(api):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


CASES = [
    ("ar_run_cash_application", {}, f"{B}/ar/cash-application/run", {"entity_id": ENTITY}),
    ("ar_apply_cash", {"bank_txn_id": "d1", "allocations": [{"invoice_id": "i1", "amount": 60.5}, {"invoice_id": "i2", "amount": 40}]},
     f"{B}/ar/cash/d1/apply", {"allocations": [{"invoice_id": "i1", "amount": 60.5}, {"invoice_id": "i2", "amount": 40.0}]}),
    ("ar_resolve_cash", {"bank_txn_id": "d1", "resolution": "not_ar", "note": "Owner top-up"},
     f"{B}/ar/cash/d1/resolve", {"resolution": "not_ar", "note": "Owner top-up"}),
    ("ar_resolve_cash", {"bank_txn_id": "d1", "resolution": "erp_payment", "payment_id": "p1"},
     f"{B}/ar/cash/d1/resolve", {"resolution": "erp_payment", "payment_id": "p1"}),
    ("ar_reverse_cash_application", {"group_id": "g1", "reason": "Applied to the wrong invoice"},
     f"{B}/ar/applications/g1/reverse", {"reason": "Applied to the wrong invoice"}),
]


@pytest.mark.parametrize("tool,args,path,body", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
async def test_cash_writes_send_the_right_body(writer, api, tool, args, path, body):
    route = api.post(path).respond(200, json={"ok": True})
    assert await call(writer, tool, args) == {"ok": True}
    assert json.loads(route.calls.last.request.content) == body


async def test_erp_payment_needs_a_payment(writer, api):
    route = api.post(f"{B}/ar/cash/d1/resolve")
    with pytest.raises(ToolError, match="payment_id"):
        await call(writer, "ar_resolve_cash", {"bank_txn_id": "d1", "resolution": "erp_payment"})
    assert not route.called


async def test_invoice_history_reads_the_trajectory(server, api):
    api.get(f"{B}/ar/invoices/i1/trajectory").respond(200, json={"invoice": {"id": "i1"}, "applications": [{"group_id": "g1"}]})
    out = await call(server, "ar_get_invoice_history", {"invoice_id": "i1"})
    assert out["applications"][0]["group_id"] == "g1"
