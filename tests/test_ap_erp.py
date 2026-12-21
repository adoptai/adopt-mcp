import json

import pytest

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

from .conftest import API, ENTITY, WS, call

B = f"/v1/org/books/{WS}"


@pytest.fixture
def writer(api):
    return build_server(Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS,
                                 entity_id=ENTITY, allow_writes=True))


async def test_reads(server, api):
    api.get(f"{B}/ap/erp/vendors-awaiting-approval").respond(200, json={"vendors": [{"id": "v1"}]})
    api.get(f"{B}/ap/erp/bills-held").respond(200, json={"bills": [{"id": "b1", "reason": "new vendor"}]})
    assert (await call(server, "ap_list_vendors_awaiting_approval"))["vendors"][0]["id"] == "v1"
    assert (await call(server, "ap_list_held_bills"))["bills"][0]["reason"] == "new vendor"


CASES = [
    ("ap_approve_vendor", {"vendor_id": "v1"}, f"{B}/ap/erp/vendors/v1/approve", {}),
    ("ap_release_bill", {"bill_id": "b1", "reason": "Amount checked"}, f"{B}/ap/erp/bills/b1/release", {"reason": "Amount checked"}),
    ("ap_release_bill", {"bill_id": "b1"}, f"{B}/ap/erp/bills/b1/release", {}),
    ("ap_retry_bill", {"bill_id": "b1"}, f"{B}/ap/erp/bills/b1/retry", {}),
    ("ap_mark_not_bill_payment", {"bank_txn_id": "t1", "note": "Owner transfer"}, f"{B}/ap/payments/t1/resolve", {"note": "Owner transfer"}),
]


@pytest.mark.parametrize("tool,args,path,body", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
async def test_writes_send_the_right_body(writer, api, tool, args, path, body):
    route = api.post(path).respond(200, json={"ok": True})
    assert await call(writer, tool, args) == {"ok": True}
    assert json.loads(route.calls.last.request.content) == body
