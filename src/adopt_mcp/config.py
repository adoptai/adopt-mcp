"""Settings: where the Adopt API is and how to log in.

Credentials come from a personal access token (client ID + secret) created on
the Adopt platform's /zapi page. They are read from the environment or from a
credentials file written by ``adopt-mcp-login`` (mode 600). Environment
variables win over the file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

DEFAULT_API_URL = "https://staging-adopt-backend-adopt-dev-ws-8000.adopt.ai"
DEFAULT_CREDENTIALS_PATH = Path.home() / ".config" / "adopt-mcp" / "credentials.json"


@dataclass
class Settings:
    api_url: str = DEFAULT_API_URL
    client_id: Optional[str] = None
    secret: Optional[str] = None
    # A ready JWT, for short local debugging only. Personal tokens are preferred.
    access_token: Optional[str] = None
    workstream_id: Optional[str] = None
    entity_id: Optional[str] = None
    # Write tools refuse to run unless this is on.
    allow_writes: bool = False
    timeout_s: float = 60.0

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

    return Settings(
        api_url=(pick("ADOPT_API_URL", "api_url") or DEFAULT_API_URL).rstrip("/"),
        client_id=pick("ADOPT_CLIENT_ID", "client_id"),
        secret=pick("ADOPT_CLIENT_SECRET", "secret"),
        access_token=pick("ADOPT_ACCESS_TOKEN", "access_token"),
        workstream_id=pick("ADOPT_WORKSTREAM_ID", "workstream_id"),
        entity_id=pick("ADOPT_ENTITY_ID", "entity_id"),
        allow_writes=_truthy(env.get("ADOPT_MCP_ALLOW_WRITES")) or bool(data.get("allow_writes")),
        timeout_s=float(env.get("ADOPT_MCP_TIMEOUT") or 60),
    )


def save_credentials(path: Path, payload: dict) -> None:
    """Write the credentials file readable by the owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
