"""The MCP assumes no environment: every required value must be given, and no
tool reaches Adopt until the configuration is complete."""
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from adopt_mcp.config import ConfigError, ConfigValidator, Settings, load_settings
from adopt_mcp.server import build_server, check

from .conftest import API
from .test_write_gate import sample

GOOD = dict(api_url=API, client_id="cid", secret="sek")


def arg(schema: dict, defs: dict):
    """A valid argument; months (YYYY-MM) need their own sample."""
    options = schema.get("anyOf", [schema])
    if any("\\d{4}-(0" in o.get("pattern", "") for o in options):
        return "2026-01"
    return sample(schema, defs)


def problems(**overrides):
    return ConfigValidator(Settings(**{**GOOD, **overrides})).problems()


def test_a_complete_configuration_passes():
    assert problems() == []
    assert problems(client_id=None, secret=None, access_token="jwt") == []


def test_nothing_given_means_no_api_address_and_no_login(tmp_path):
    settings = load_settings({"ADOPT_MCP_CREDENTIALS": str(tmp_path / "none.json")})
    assert settings.api_url is None
    found = ConfigValidator(settings).problems()
    assert any(p.startswith("ADOPT_API_URL") and "no default" in p for p in found)
    assert any("ADOPT_CLIENT_ID and ADOPT_CLIENT_SECRET" in p for p in found)


@pytest.mark.parametrize("url,ok", [
    ("https://api.adopt.example", True),
    ("http://localhost:8000", True),
    ("http://127.0.0.1:8000", True),
    ("http://api.adopt.example", False),
    ("api.adopt.example", False),
    ("ftp://api.adopt.example", False),
])
def test_api_address_must_be_a_real_https_address(url, ok):
    assert (problems(api_url=url) == []) is ok


def test_half_a_login_names_the_missing_half():
    assert problems(secret=None) == ["ADOPT_CLIENT_SECRET: the personal access token's secret."]
    assert problems(client_id=None) == ["ADOPT_CLIENT_ID: the personal access token's client ID."]


def test_a_bad_timeout_is_reported_not_a_crash(tmp_path):
    settings = load_settings({"ADOPT_MCP_CREDENTIALS": str(tmp_path / "none.json"), "ADOPT_API_URL": API,
                              "ADOPT_CLIENT_ID": "c", "ADOPT_CLIENT_SECRET": "s", "ADOPT_MCP_TIMEOUT": "soon"})
    assert ConfigValidator(settings).problems() == ["ADOPT_MCP_TIMEOUT must be a number of seconds, not 'soon'."]
    assert problems(timeout_s=0) == ["ADOPT_MCP_TIMEOUT must be more than 0 seconds."]


def test_require_lists_every_problem_at_once():
    with pytest.raises(ConfigError) as err:
        ConfigValidator(Settings()).require()
    assert len(err.value.problems) == 2
    assert "ADOPT_API_URL" in str(err.value) and "ADOPT_CLIENT_ID" in str(err.value)


async def test_no_tool_reaches_adopt_until_the_configuration_is_complete(api):
    server = build_server(Settings(client_id="cid", secret="sek", allow_writes=True))  # no API address
    for tool in await server.list_tools():
        schema = tool.input_schema
        args = {k: arg(v, schema.get("$defs", {})) for k, v in schema["properties"].items()
                if k in schema.get("required", [])}
        with pytest.raises(ToolError, match="not set up"):
            await server.call_tool(tool.name, args)
    assert not api.calls


def test_check_says_what_is_missing(capsys):
    assert check(Settings()) == 2
    assert "ADOPT_API_URL" in capsys.readouterr().err


def test_check_passes_when_the_login_works(api, capsys):
    api.post("/v1/users/validate-token").respond(200, json={"valid": True, "user_email": "me@adopt.example"})
    assert check(Settings(**GOOD)) == 0
    assert "Ready." in capsys.readouterr().out


def test_the_code_names_no_environment():
    src = Path(__file__).resolve().parents[1] / "src" / "adopt_mcp"
    text = "".join(p.read_text() for p in src.glob("*.py"))
    for word in ("staging-adopt", "adopt-dev", "-ws-8000"):
        assert word not in text
