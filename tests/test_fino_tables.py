"""Fino draws tables with a tool, not in its text; the answer must carry them."""
import json

from adopt_mcp.tools_fino import extract_answer, extract_tables

from .conftest import WS, call

H = "/v1/end-user/agent-harness"


def table_event(rows):
    return {"kind": "tool_use", "name": "render_ui", "input": {
        "type": "data-table",
        "columns": json.dumps([{"key": "inv", "label": "Invoice"}, {"key": "amt", "label": "Open amount", "align": "end"}]),
        "rows": json.dumps(rows)}}


TURN_1 = [{"kind": "user_message", "turn_id": "t1", "text": "first"},
          table_event([{"inv": "1001", "amt": "$10.00"}]),
          {"kind": "final", "body": "First answer. See the table above."}]
TURN_2 = [{"kind": "user_message", "turn_id": "t2", "text": "second"},
          {"kind": "tool_use", "name": "db_query", "input": {"sql": "select 1"}},
          table_event([{"inv": "2001", "amt": "$20.00"}, {"inv": "2002", "amt": "$30.00"}]),
          {"kind": "final", "body": "Second answer."}]
TRANSCRIPT = {"events": TURN_1 + TURN_2}


def test_tables_come_back_with_labels_and_rows():
    assert extract_tables(TRANSCRIPT) == [{"columns": ["Invoice", "Open amount"], "rows": [
        {"Invoice": "2001", "Open amount": "$20.00"}, {"Invoice": "2002", "Open amount": "$30.00"}]}]


def test_an_earlier_turn_gives_its_own_answer_and_table():
    assert extract_answer(TRANSCRIPT, "t1") == "First answer. See the table above."
    assert extract_tables(TRANSCRIPT, "t1")[0]["rows"] == [{"Invoice": "1001", "Open amount": "$10.00"}]
    assert extract_answer(TRANSCRIPT) == "Second answer."


def test_other_drawings_and_broken_tables_are_left_out():
    events = [{"kind": "user_message", "turn_id": "t1"},
              {"kind": "tool_use", "name": "render_ui", "input": {"type": "chart", "rows": "[]"}},
              {"kind": "tool_use", "name": "render_ui", "input": {"type": "data-table", "columns": "not json", "rows": "[]"}},
              {"kind": "final", "body": "No table."}]
    assert extract_tables({"events": events}) == []


async def test_get_answer_returns_tables_and_a_finished_status(server, api):
    api.get(f"{H}/turns/t2/status").respond(200, json={"terminal": True, "status": "RUNNING", "stage": "saving_outputs"})
    api.get(f"{H}/conversations/c1/transcript").respond(200, json=TRANSCRIPT)
    out = await call(server, "fino_get_answer", {"conversation_id": "c1", "turn_id": "t2", "workstream_id": WS})
    assert out["done"] is True and out["status"] == "FINISHED"
    assert out["answer"] == "Second answer." and len(out["tables"][0]["rows"]) == 2
