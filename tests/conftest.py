import json

import pytest
import respx

from adopt_mcp.config import Settings
from adopt_mcp.server import build_server

API = "https://adopt.test"
WS = "ws-1"
ENTITY = "ent-1"


@pytest.fixture
def settings():
    return Settings(api_url=API, client_id="cid", secret="sek", workstream_id=WS, entity_id=ENTITY)


@pytest.fixture
def api():
    with respx.mock(base_url=API, assert_all_called=False) as mock:
        mock.post("/v1/users/api-token").respond(
            200, json={"access_token": "jwt-1", "refresh_token": "r", "expires_in": 3600}
        )
        yield mock


@pytest.fixture
def server(settings, api):
    return build_server(settings)


async def call(server, name, args=None):
    """Call a tool and return its structured result, or raise on a tool error."""
    result = await server.call_tool(name, args or {})
    if result.is_error:
        raise AssertionError(result.content[0].text)
    if result.structured_content is not None:
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(result.content[0].text)
