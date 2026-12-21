import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import Settings, load_settings, save_credentials
from adopt_mcp.server import build_server

from .conftest import API, call


async def test_whoami_exchanges_token_and_validates(server, api):
    validate = api.post("/v1/users/validate-token").respond(
        200, json={"valid": True, "org_id": "org-9", "user_id": "u-1", "user_email": "a@b.c"}
    )
    out = await call(server, "adopt_whoami")
    assert out["logged_in"] is True
    assert out["org_id"] == "org-9"
    assert out["writes_enabled"] is False
    token_call = api.calls[0].request
    assert json.loads(token_call.content) == {"client_id": "cid", "secret": "sek"}
    assert validate.calls.last.request.headers["Authorization"] == "Bearer jwt-1"


async def test_token_is_reused_until_expiry(server, api):
    api.post("/v1/users/validate-token").respond(200, json={"valid": True})
    await call(server, "adopt_whoami")
    await call(server, "adopt_whoami")
    assert api.routes[0].call_count == 1  # one exchange for both calls


async def test_401_triggers_one_relogin(server, api):
    route = api.get("/v1/org/books/client")
    route.side_effect = [
        __import__("httpx").Response(401, json={"detail": "Token has expired"}),
        __import__("httpx").Response(200, json={"workstream": {"id": "ws-1"}, "multiple": False}),
    ]
    out = await call(server, "books_get_client")
    assert out["workstream"]["id"] == "ws-1"
    assert api.routes[0].call_count == 2  # logged in twice


async def test_bad_credentials_give_a_clear_error(settings, api):
    api.post("/v1/users/api-token").respond(401, json={"detail": "bad secret"})
    server = build_server(settings)
    with pytest.raises(ToolError, match=r"Login failed \(401\)"):
        await server.call_tool("adopt_whoami", {})


async def test_no_credentials_explains_how_to_log_in(api):
    server = build_server(Settings(api_url=API))
    with pytest.raises(ToolError, match="adopt-mcp-login"):
        await server.call_tool("adopt_whoami", {})


def test_settings_env_wins_over_file_and_hides_secrets(tmp_path):
    path = tmp_path / "creds.json"
    save_credentials(path, {"client_id": "file-id", "secret": "file-secret", "api_url": "https://x.test/"})
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    s = load_settings({"ADOPT_MCP_CREDENTIALS": str(path), "ADOPT_CLIENT_ID": "env-id"})
    assert s.client_id == "env-id" and s.secret == "file-secret" and s.api_url == "https://x.test"
    assert "file-secret" not in repr(s)
    assert s.allow_writes is False
