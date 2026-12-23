"""Ask Fino: put a question to Adopt's finance agent and read its answer.

A question starts an agent-harness turn in a Books conversation, the same as
typing in Ask Fino. It does not change the books by itself, but it does
create a conversation and use an agent run.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Annotated, Any, Optional

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from .core import READ, AdoptTools, tool_errors
from .tools_books import WorkstreamId

HARNESS = "/v1/end-user/agent-harness"
POLL_S = 3.0
ASK = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True)


def _texts(content: Any) -> list[str]:
    if isinstance(content, str):
        return [content]
    out: list[str] = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") in (None, "text") and isinstance(block.get("text"), str):
                out.append(block["text"])
            elif isinstance(block, str):
                out.append(block)
    return out


def _events(transcript: Any) -> list:
    if isinstance(transcript, list):
        return transcript
    if isinstance(transcript, dict):
        for key in ("events", "items", "messages", "transcript"):
            value = transcript.get(key)
            if isinstance(value, list):
                return value
    return []


def _turn_events(transcript: Any, turn_id: Optional[str] = None) -> list:
    """The events of one turn. A turn starts at its user message, and only that
    event carries the turn id, so the events up to the next user message are
    the turn's. With no turn id: the last turn."""
    turns: list[tuple[Optional[str], list]] = []
    for ev in _events(transcript):
        if not isinstance(ev, dict):
            continue
        if ev.get("kind") == "user_message" or not turns:
            turns.append((ev.get("turn_id"), []))
        turns[-1][1].append(ev)
    if not turns:
        return []
    if turn_id:
        for tid, events in turns:
            if tid == turn_id:
                return events
    return turns[-1][1]


def extract_answer(transcript: Any, turn_id: Optional[str] = None) -> Optional[str]:
    """The assistant's final text for a turn (or the last turn), from the
    transcript's event list. Tolerant of the event shapes the harness emits."""
    texts: list[str] = []
    finals: list[str] = []
    for ev in _turn_events(transcript, turn_id):
        # The harness's own answer event: {"kind": "final", "body": "..."}.
        if ev.get("kind") == "final" and isinstance(ev.get("body"), str):
            finals.append(ev["body"])
            continue
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else ev
        role = payload.get("role") or ev.get("role")
        kind = str(ev.get("type") or ev.get("event_type") or ev.get("kind") or "")
        if role == "assistant":
            texts.extend(_texts(payload.get("content") or payload.get("text")))
        elif kind in ("assistant_message", "assistant_text", "final_answer", "message_complete"):
            texts.extend(_texts(payload.get("text") or payload.get("content")))
    for pool in (finals, texts):
        pool = [t.strip() for t in pool if t and t.strip()]
        if pool:
            return pool[-1]
    return None


def _json_list(value: Any) -> list:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def extract_tables(transcript: Any, turn_id: Optional[str] = None) -> list[dict]:
    """The tables Fino drew in a turn. Fino shows a table with its `render_ui`
    tool rather than in its text, so the answer can say "the table above" and
    carry no figures. Each table comes back as its column labels and its rows."""
    tables: list[dict] = []
    for ev in _turn_events(transcript, turn_id):
        if ev.get("kind") != "tool_use" or ev.get("name") != "render_ui":
            continue
        spec = ev.get("input") if isinstance(ev.get("input"), dict) else {}
        if spec.get("type") != "data-table":
            continue
        columns = [c for c in _json_list(spec.get("columns")) if isinstance(c, dict) and c.get("key")]
        rows = [r for r in _json_list(spec.get("rows")) if isinstance(r, dict)]
        if not columns or not rows:
            continue
        labels = [str(c.get("label") or c["key"]) for c in columns]
        table: dict = {"columns": labels,
                       "rows": [{label: row.get(c["key"]) for label, c in zip(labels, columns)} for row in rows]}
        if isinstance(spec.get("title"), str) and spec["title"].strip():
            table["title"] = spec["title"].strip()
        tables.append(table)
    return tables


def _status(state: dict, done: bool) -> Optional[str]:
    """Adopt can still say RUNNING while it saves a finished answer. Once the
    turn is over, say so, rather than leave a caller waiting on a done turn."""
    status = state.get("status")
    return "FINISHED" if done and status == "RUNNING" else status


def _tail(transcript: Any, n: int = 3) -> str:
    events = _events(transcript)[-n:]
    return json.dumps(events, default=str)[:3000]


def register(mcp: MCPServer, ctx: AdoptTools) -> None:
    async def status(turn_id: str, conversation_id: str) -> dict:
        return await ctx.client.get(f"{HARNESS}/turns/{turn_id}/status", conversation_id=conversation_id)

    async def answer(conversation_id: str, turn_id: Optional[str], ws: Optional[str]) -> dict:
        transcript = await ctx.client.get(f"{HARNESS}/conversations/{conversation_id}/transcript", workstream_id=ws)
        text = extract_answer(transcript, turn_id)
        out: dict = {"answer": text}
        tables = extract_tables(transcript, turn_id)
        if tables:
            out["tables"] = tables
        if text is None:
            out["transcript_tail"] = _tail(transcript)
        return out

    @mcp.tool(annotations=ASK)
    @tool_errors
    async def fino_ask(
        question: Annotated[str, Field(min_length=1, max_length=8000, description="The question for Fino, in plain language.")],
        conversation_id: Annotated[Optional[str], Field(description="Continue this Fino conversation. Omit to start a new one.")] = None,
        wait_seconds: Annotated[int, Field(ge=0, le=600, description="How long to wait for the answer. 0 returns at once; then use fino_get_answer.")] = 240,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Ask Fino, Adopt's finance agent, a question about the books (cash,
        forecasts, vendors, AR/AP, anomalies). Waits for the answer up to
        wait_seconds; if Fino is still working, returns the IDs to pass to
        fino_get_answer. Tables Fino draws come back under `tables`, beside the
        text in `answer`. Ask questions only: Fino can propose changes, and
        nothing should be approved through it from here."""
        ws = await ctx.workstream(workstream_id)
        cid = conversation_id or str(uuid.uuid4())
        started = await ctx.client.post(
            f"{HARNESS}/turns",
            json={"conversation_id": cid, "user_message": question, "workstream_id": ws, "surface": "books"},
        )
        turn_id = started.get("turn_id")
        cid = started.get("conversation_id") or cid
        result: dict = {"conversation_id": cid, "turn_id": turn_id, "done": False}
        deadline = time.monotonic() + wait_seconds
        state: dict = {}
        while turn_id and time.monotonic() < deadline:
            await asyncio.sleep(POLL_S)
            state = await status(turn_id, cid)
            if state.get("terminal"):
                result["done"] = True
                break
        result["status"] = _status(state, result["done"])
        result["stage"] = state.get("stage")
        if result["done"]:
            result.update(await answer(cid, turn_id, ws))
        return result

    @mcp.tool(annotations=READ)
    @tool_errors
    async def fino_get_answer(
        conversation_id: Annotated[str, Field(description="Conversation ID from fino_ask, or from a run in fino_list_routine_runs.")],
        turn_id: Annotated[Optional[str], Field(description="Turn ID from fino_ask. Omit for the latest answer.")] = None,
        workstream_id: WorkstreamId = None,
    ) -> dict:
        """Check on a Fino question asked earlier, or read a routine run's
        result: whether Fino is done, its answer, and any tables it drew."""
        ws = await ctx.workstream(workstream_id)
        out: dict = {"conversation_id": conversation_id, "turn_id": turn_id}
        if turn_id:
            state = await status(turn_id, conversation_id)
            done = bool(state.get("terminal"))
            out.update(done=done, status=_status(state, done), stage=state.get("stage"))
            if not out["done"]:
                return out
        out.update(await answer(conversation_id, turn_id, ws))
        return out
