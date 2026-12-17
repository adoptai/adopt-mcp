"""Shared state and helpers for the tool modules."""
from __future__ import annotations

import functools
from typing import Any, Awaitable, Callable, Optional

import httpx
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .client import AdoptClient, AdoptError
from .config import Settings

BOOKS = "/v1/org/books"

# Fields that carry the source system's raw record or plumbing, not facts an
# agent reasons about. Dropped unless a tool is called with full=True.
NOISE_KEYS = frozenset({"raw", "metadata", "binding_id", "external_id", "is_deleted", "synced_at", "connection_id"})


def compact(value: Any) -> Any:
    """Drop empty values and raw/plumbing fields, recursively."""
    if isinstance(value, dict):
        return {
            k: compact(v) for k, v in value.items()
            if k not in NOISE_KEYS and v is not None and v != "" and v != [] and v != {}
        }
    if isinstance(value, list):
        return [compact(v) for v in value]
    return value


READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)


class AdoptTools:
    """Holds the API client and the resolved workstream for the tools."""

    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.settings = settings
        self._transport = transport
        self._client: Optional[AdoptClient] = None
        self._workstream: Optional[str] = settings.workstream_id

    @property
    def client(self) -> AdoptClient:
        if self._client is None:
            self._client = AdoptClient(self.settings, transport=self._transport)
        return self._client

    async def workstream(self, workstream_id: Optional[str] = None) -> str:
        if workstream_id:
            return workstream_id
        if self._workstream:
            return self._workstream
        body = await self.client.get(f"{BOOKS}/client")
        ws = body.get("workstream") if isinstance(body, dict) else None
        if ws and ws.get("id"):
            self._workstream = ws["id"]
            return self._workstream
        options = [
            f"{w.get('name')} ({w.get('id')})" for w in (body.get("workstreams") or []) if isinstance(w, dict)
        ]
        raise AdoptError(
            "This organisation has several Books workstreams; pass workstream_id. Options: "
            + "; ".join(options)
        )

    def entity(self, entity_id: Optional[str]) -> Optional[str]:
        return entity_id or self.settings.entity_id


def tool_errors(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    """Compact the result (unless full=True) and turn API failures into tool
    errors the model can read and act on."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            result = await fn(*args, **kwargs)
            return result if kwargs.get("full") else compact(result)
        except AdoptError as exc:
            raise ToolError(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ToolError(f"Could not reach the Adopt API: {exc.__class__.__name__}: {exc}") from exc

    return wrapper
