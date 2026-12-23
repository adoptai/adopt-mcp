"""Shared state and helpers for the tool modules."""
from __future__ import annotations

import functools
from typing import Any, Awaitable, Callable, Optional

import httpx
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .client import AdoptClient, AdoptError
from .config import ConfigError, ConfigValidator, Settings

BOOKS = "/v1/org/books"

# Fields that carry the source system's raw record or plumbing, not facts an
# agent reasons about. Dropped unless a tool is called with full=True.
NOISE_KEYS = frozenset({"raw", "metadata", "binding_id", "external_id", "is_deleted", "synced_at", "connection_id"})


def compact(value: Any, top: bool = True) -> Any:
    """Drop empty values and raw/plumbing fields, recursively. A top-level
    empty list stays, so "no rows" reads as rows: [] rather than {}."""
    if isinstance(value, dict):
        return {
            k: compact(v, False) for k, v in value.items()
            if k not in NOISE_KEYS and v is not None and v != "" and v != {} and (v != [] or top)
        }
    if isinstance(value, list):
        return [compact(v, False) for v in value]
    return value


READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
# A write that can be repeated safely or undone in Adopt.
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
# A write that cannot be taken back from here: it posts, sends or writes off.
FINAL = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=True)

WRITES_OFF = (
    "Writes are off for this MCP server, so nothing was changed. To allow changes, "
    "restart it with ADOPT_MCP_ALLOW_WRITES=1."
)


class AdoptTools:
    """Holds the API client and the resolved workstream for the tools."""

    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.settings = settings
        self._transport = transport
        self._client: Optional[AdoptClient] = None
        self._workstream: Optional[str] = settings.workstream_id
        self._entities: dict[str, list[dict]] = {}  # per workstream, read once

    @property
    def client(self) -> AdoptClient:
        """The API client. Refuses, naming every missing value, until the
        configuration is complete: no tool reaches Adopt before that."""
        if self._client is None:
            ConfigValidator(self.settings).require()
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

    async def resolve_entity(self, entity_id: Optional[str] = None, workstream_id: Optional[str] = None) -> str:
        """The entity a tool acts on. Never guessed in silence:

        1. the entity_id passed to the tool;
        2. the entity saved in the configuration, when the call is for the
           configured workstream (a saved entity belongs to one workstream);
        3. the workstream's only entity, when it has exactly one.

        With several entities and none named, the tool fails and lists them.
        """
        if entity_id:
            return entity_id
        ws = await self.workstream(workstream_id)
        saved, saved_ws = self.settings.entity_id, self.settings.workstream_id
        if saved and (not saved_ws or saved_ws == ws):
            return saved
        entities = self._entities.get(ws)
        if entities is None:
            body = await self.client.get(f"{BOOKS}/{ws}/entities", heal="false")
            rows = body.get("entities") if isinstance(body, dict) else body
            entities = [e for e in (rows or []) if isinstance(e, dict) and e.get("id")]
            self._entities[ws] = entities
        if len(entities) == 1:
            return entities[0]["id"]
        if not entities:
            raise AdoptError("These books have no entity yet, so there is nothing to read or change. Add one in Adopt first.")
        options = "; ".join(f"{e.get('name') or 'Unnamed'} ({e['id']})" for e in entities)
        raise AdoptError(
            f"These books have {len(entities)} entities and none was chosen, so nothing was read or changed. "
            f"Pass entity_id. Options: {options}"
        )

    def require_writes(self) -> None:
        """Refuse a write unless the server was started with writes on. An
        incomplete setup is reported first: it is the thing to fix first."""
        ConfigValidator(self.settings).require()
        if not self.settings.allow_writes:
            raise AdoptError(WRITES_OFF)

    def path(self, ws: str, tail: str) -> str:
        return f"{BOOKS}/{ws}/{tail}"

    async def write(self, tail: str, body: Optional[dict] = None, workstream_id: Optional[str] = None) -> Any:
        """Gate, resolve the workstream, then POST to /v1/org/books/{ws}/{tail}."""
        self.require_writes()
        ws = await self.workstream(workstream_id)
        return await self.client.post(self.path(ws, tail), json=body if body is not None else {})


def tool_errors(fn: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    """Compact the result (unless full=True) and turn API failures into tool
    errors the model can read and act on."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            result = await fn(*args, **kwargs)
            return result if kwargs.get("full") else compact(result)
        except (AdoptError, ConfigError) as exc:
            raise ToolError(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ToolError(f"Could not reach the Adopt API: {exc.__class__.__name__}: {exc}") from exc

    return wrapper
