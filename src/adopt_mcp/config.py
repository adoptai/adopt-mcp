"""Settings: where the Adopt API is and how to log in.

Nothing here has a built-in environment. The API address and the login must be
given, through the environment or the credentials file written by
``adopt-mcp-login`` (mode 600); environment variables win over the file.
``ConfigValidator`` checks them, and no tool runs until every required value
is present and well formed.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional
from urllib.parse import urlsplit

DEFAULT_CREDENTIALS_PATH = Path.home() / ".config" / "adopt-mcp" / "credentials.json"


@dataclass
class Settings:
    # No default on purpose: the MCP never assumes staging, dev or production.
    api_url: Optional[str] = None
    client_id: Optional[str] = None
    secret: Optional[str] = None
    # A ready JWT, for short local debugging only. Personal tokens are preferred.
    access_token: Optional[str] = None
    workstream_id: Optional[str] = None
    entity_id: Optional[str] = None
    # Write tools refuse to run unless this is on.
    allow_writes: bool = False
    timeout_s: float = 60.0
    # Values that were given but could not be read (e.g. a timeout that is not a number).
    load_problems: tuple[str, ...] = ()

    @property
    def has_login(self) -> bool:
        return bool(self.access_token or (self.client_id and self.secret))

    def __repr__(self) -> str:  # never print secrets
        return (
            f"Settings(api_url={self.api_url!r}, client_id={'set' if self.client_id else None}, "
            f"secret={'set' if self.secret else None}, access_token={'set' if self.access_token else None}, "
            f"workstream_id={self.workstream_id!r}, entity_id={self.entity_id!r}, allow_writes={self.allow_writes})"
        )


def _truthy(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def credentials_path(env: Mapping[str, str] = os.environ) -> Path:
    raw = env.get("ADOPT_MCP_CREDENTIALS")
    return Path(raw).expanduser() if raw else DEFAULT_CREDENTIALS_PATH


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    data: dict = {}
    path = credentials_path(env)
    if path.is_file():
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            data = {}

    def pick(env_key: str, file_key: str) -> Optional[str]:
        value = env.get(env_key) or data.get(file_key)
        return value.strip() if isinstance(value, str) and value.strip() else None

    problems: list[str] = []
    timeout_s = 60.0
    raw_timeout = env.get("ADOPT_MCP_TIMEOUT")
    if raw_timeout:
        try:
            timeout_s = float(raw_timeout)
        except ValueError:
            problems.append(f"ADOPT_MCP_TIMEOUT must be a number of seconds, not {raw_timeout!r}.")

    api_url = pick("ADOPT_API_URL", "api_url")
    return Settings(
        api_url=api_url.rstrip("/") if api_url else None,
        client_id=pick("ADOPT_CLIENT_ID", "client_id"),
        secret=pick("ADOPT_CLIENT_SECRET", "secret"),
        access_token=pick("ADOPT_ACCESS_TOKEN", "access_token"),
        workstream_id=pick("ADOPT_WORKSTREAM_ID", "workstream_id"),
        entity_id=pick("ADOPT_ENTITY_ID", "entity_id"),
        allow_writes=_truthy(env.get("ADOPT_MCP_ALLOW_WRITES")) or bool(data.get("allow_writes")),
        timeout_s=timeout_s,
        load_problems=tuple(problems),
    )


class ConfigError(Exception):
    """The MCP is not fully set up. ``problems`` names every missing or wrong value."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(
            "The Adopt MCP is not set up, so no tool can run. Missing or wrong:\n"
            + "\n".join(f"- {p}" for p in problems)
            + "\nFix: run `adopt-mcp-login --api-url <your Adopt API address>`, or set these in the "
            "MCP client's env config. Check with `adopt-mcp --check`."
        )


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigValidator:
    """Checks that every value the MCP needs was given, and given well.

    Required: the Adopt API address (no default, any environment) and a login
    (a personal access token's client ID and secret, or a ready access token).
    The workstream and entity are optional: tools find them or ask.
    """

    def __init__(self, settings: Settings):
        self.settings = settings

    def problems(self) -> list[str]:
        s = self.settings
        found = list(s.load_problems)
        if not s.api_url:
            found.append(
                "ADOPT_API_URL: the address of the Adopt API to use. There is no default; "
                "give the one for the environment you mean."
            )
        else:
            url = urlsplit(s.api_url)
            if url.scheme not in ("http", "https") or not url.hostname:
                found.append(f"ADOPT_API_URL: {s.api_url!r} is not a web address like https://api.example.com.")
            elif url.scheme == "http" and url.hostname not in LOCAL_HOSTS:
                found.append("ADOPT_API_URL: must use https (http is allowed only for localhost).")
        if not s.access_token:
            if not s.client_id and not s.secret:
                found.append(
                    "ADOPT_CLIENT_ID and ADOPT_CLIENT_SECRET: a personal access token from the Adopt "
                    "/zapi page (`adopt-mcp-login` saves it)."
                )
            elif not s.client_id:
                found.append("ADOPT_CLIENT_ID: the personal access token's client ID.")
            elif not s.secret:
                found.append("ADOPT_CLIENT_SECRET: the personal access token's secret.")
        if s.timeout_s <= 0:
            found.append("ADOPT_MCP_TIMEOUT must be more than 0 seconds.")
        return found

    def require(self) -> Settings:
        found = self.problems()
        if found:
            raise ConfigError(found)
        return self.settings


def save_credentials(path: Path, payload: dict) -> None:
    """Write the credentials file readable by the owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
