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
    tasks = api.get(f"{B}/ar/tasks").respond(200, json={"items": [{"id": "a1"}]})
    api.get(f"{B}/ar/sending/needs-you").respond(200, json={"enabled": True, "items": [{"touch_id": "t1"}]})
    api.get(f"{B}/ar/touches/t1/send-preview").respond(200, json={"to": ["ap@customer.test"], "subject": "Invoice 1001"})
    assert (await call(server, "ar_list_tasks"))["items"][0]["id"] == "a1"
    assert tasks.calls.last.request.url.params["entity_id"] == ENTITY
    assert (await call(server, "ar_list_sending_needs_you"))["items"][0]["touch_id"] == "t1"
    assert (await call(server, "ar_get_send_preview", {"touch_id": "t1"}))["subject"] == "Invoice 1001"


CASES = [
    ("ar_send_touch", {"touch_id": "t1"}, f"{B}/ar/touches/t1/send", {}),
    ("ar_send_touch", {"touch_id": "t1", "subject": "Reminder"}, f"{B}/ar/touches/t1/send", {"subject": "Reminder"}),
    ("ar_cancel_send", {"touch_id": "t1"}, f"{B}/ar/touches/t1/cancel-send", {}),
    ("ar_mark_touch_sent", {"touch_id": "t1", "body": "Sent from Gmail"}, f"{B}/ar/touches/t1/mark-sent", {"body": "Sent from Gmail"}),
    ("ar_discard_touch", {"touch_id": "t1", "reason": "Customer paid"}, f"{B}/ar/touches/t1/discard", {"reason": "Customer paid"}),
    ("ar_complete_task", {"action_id": "a1"}, f"{B}/ar/tasks/a1/complete", {"outcome": "done"}),
    ("ar_complete_task", {"action_id": "a1", "outcome": "dismissed", "note": "Duplicate"}, f"{B}/ar/tasks/a1/complete",
     {"outcome": "dismissed", "note": "Duplicate"}),
]


@pytest.mark.parametrize("tool,args,path,body", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
async def test_writes_send_the_right_body(writer, api, tool, args, path, body):
    route = api.post(path).respond(200, json={"ok": True})
    assert await call(writer, tool, args) == {"ok": True}
    assert json.loads(route.calls.last.request.content) == body


async def test_only_sending_is_destructive(server):
    hints = {t.name: t.annotations.destructive_hint for t in await server.list_tools()
             if t.name in {"ar_send_touch", "ar_mark_touch_sent", "ar_discard_touch", "ar_cancel_send"}}
    assert hints == {"ar_send_touch": True, "ar_mark_touch_sent": False, "ar_discard_touch": False, "ar_cancel_send": False}
