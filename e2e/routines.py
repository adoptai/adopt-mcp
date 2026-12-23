"""Routines end to end: create, edit, watch a run, delete.

Routines are switched on per organisation by Adopt staff. While they are off
this checks that every tool says so clearly; the four scenarios need them on.
"""
from __future__ import annotations

import asyncio
import re
import sys
import time

from harness import WORKSTREAM, body, call, connect, finish, note, record

PROMPT = "List the five largest open receivables. Change nothing."
PROMPT_2 = "List the three largest open receivables. Change nothing."
CRON, CRON_2, ZONE = "0 9 * * 1", "30 7 * * 1-5", "America/New_York"
RUN_TIMEOUT_S = 8 * 60
FINAL_STATUSES = ("done", "failed", "skipped", "stopped")
NO_SUCH = "00000000-0000-4000-8000-000000000000"
CREATE = {"name": "e2e never made", "prompt": PROMPT, "cron_expr": CRON, "timezone": ZONE}


async def tool(client, tool_name: str, /, **args):
    """Call a tool that takes no workstream."""
    return body(await client.call_tool(tool_name, args))


def error(result) -> str:
    return result.get("_error", "")


def refused(result, *words: str) -> bool:
    text = error(result)
    return bool(text) and "Traceback" not in text and any(w.lower() in text.lower() for w in words)


async def listed(client) -> dict:
    out = await call(client, "fino_list_routines")
    if error(out):
        raise RuntimeError(f"fino_list_routines failed: {error(out)}")
    return {r["id"]: r for r in out["routines"]}


async def writes_off() -> bool:
    """Every changing tool refuses with writes off. Returns whether routines are on."""
    async with connect(writes=False) as client:
        status = await tool(client, "fino_routines_status")
        record(isinstance(status.get("enabled"), bool), f"status answers with writes off: {status}")
        attempts = {
            "fino_create_routine": await call(client, "fino_create_routine", **CREATE),
            "fino_update_routine": await tool(client, "fino_update_routine", routine_id=NO_SUCH, name="x"),
        }
        for name in ("fino_pause_routine", "fino_resume_routine", "fino_run_routine_now", "fino_delete_routine"):
            attempts[name] = await tool(client, name, routine_id=NO_SUCH)
        for name, out in attempts.items():
            record("Writes are off" in error(out), f"writes off: {name} refuses")
        if not status.get("enabled"):
            await not_enabled(client, writes=False)
        return bool(status.get("enabled"))


async def not_enabled(client, writes: bool) -> None:
    """With routines off, each tool that reaches Adopt says they are not enabled."""
    outs = {
        "fino_list_routines": await call(client, "fino_list_routines"),
        "fino_get_routine": await tool(client, "fino_get_routine", routine_id=NO_SUCH),
        "fino_list_routine_runs": await tool(client, "fino_list_routine_runs", routine_id=NO_SUCH),
    }
    if writes:
        outs["fino_create_routine"] = await call(client, "fino_create_routine", **CREATE)
        outs["fino_update_routine"] = await tool(client, "fino_update_routine", routine_id=NO_SUCH, name="x")
        for name in ("fino_pause_routine", "fino_resume_routine", "fino_run_routine_now", "fino_delete_routine"):
            outs[name] = await tool(client, name, routine_id=NO_SUCH)
    for name, out in outs.items():
        record(refused(out, "not enabled"), f"routines off, writes {'on' if writes else 'off'}: {name} says so: {error(out)}")


async def create(client, name: str) -> str:
    made = await call(client, "fino_create_routine", name=name, prompt=PROMPT, cron_expr=CRON, timezone=ZONE)
    if not record(bool(made.get("id")), f"create returns an id {error(made)}"):
        return ""
    return made["id"]


async def check_created(client, rid: str, name: str) -> None:
    want = {"name": name, "prompt": PROMPT, "cron_expr": CRON, "timezone": ZONE, "paused": False}
    got = await tool(client, "fino_get_routine", routine_id=rid)
    record({k: got.get(k) for k in want} == want, f"get returns what was created {error(got)}")
    record(bool(got.get("next_run_at")), f"next run: {got.get('next_run_at')}")
    row = (await listed(client)).get(rid, {})
    record({k: row.get(k) for k in want} == want, "list has the same routine")


async def check_refusals(client, name: str) -> None:
    before = set(await listed(client))
    bad = {"name": name + " bad", "prompt": PROMPT, "timezone": ZONE}
    out = await call(client, "fino_create_routine", **bad, cron_expr="every monday")
    record(refused(out, "cron_expr"), "a schedule that is not cron is refused")
    out = await call(client, "fino_create_routine", **bad, cron_expr="0 9 31 2 *")
    record(refused(out, "schedule"), f"a cron Adopt does not accept is refused: {error(out)}")
    out = await call(client, "fino_create_routine", name=name + " bad", cron_expr=CRON)
    record(refused(out, "prompt"), "a missing prompt is refused")
    out = await call(client, "fino_create_routine", **{**bad, "timezone": "Not/AZone"}, cron_expr=CRON)
    record(refused(out, "time zone"), f"an unknown time zone is refused: {error(out)}")
    extra = set(await listed(client)) - before
    record(not extra, "refused creates left nothing behind")
    for rid in extra:
        await tool(client, "fino_delete_routine", routine_id=rid)


async def edit(client, rid: str, name: str) -> None:
    def same(got: dict, **want) -> bool:
        return all(got.get(k) == v for k, v in want.items())

    await tool(client, "fino_update_routine", routine_id=rid, name=name, cron_expr=CRON_2)
    got = await tool(client, "fino_get_routine", routine_id=rid)
    record(same(got, name=name, cron_expr=CRON_2, prompt=PROMPT, timezone=ZONE), f"name and schedule changed, the rest did not {error(got)}")
    await tool(client, "fino_update_routine", routine_id=rid, prompt=PROMPT_2)
    got = await tool(client, "fino_get_routine", routine_id=rid)
    record(same(got, name=name, cron_expr=CRON_2, prompt=PROMPT_2, timezone=ZONE), f"only the prompt changed {error(got)}")
    out = await tool(client, "fino_update_routine", routine_id=rid)
    record(refused(out, "Nothing to change"), "an update with nothing to change is refused")
    for name_, paused in (("fino_pause_routine", True), ("fino_resume_routine", False)):
        await tool(client, name_, routine_id=rid)
        got = await tool(client, "fino_get_routine", routine_id=rid)
        record(got.get("paused") is paused and bool(got.get("next_run_at")) is not paused,
               f"{name_}: paused={got.get('paused')}, next run {got.get('next_run_at')}")


async def watch(client, rid: str) -> None:
    started = await tool(client, "fino_run_routine_now", routine_id=rid)
    if not record(not error(started), f"run now is accepted {error(started)}"):
        return
    deadline, run, out = time.monotonic() + RUN_TIMEOUT_S, {}, {}
    while time.monotonic() < deadline:
        out = await tool(client, "fino_list_routine_runs", routine_id=rid)
        run = (out.get("runs") or [{}])[0]
        if run.get("status") in FINAL_STATUSES:
            break
        await asyncio.sleep(10)
    record(run.get("status") == "done",
           f"the run finished: status={run.get('status')}, reason={run.get('reason')}, fields={sorted(run)} {error(out)}")
    cid = run.get("conversation_id")
    if not record(bool(cid), "the run names its conversation"):
        return
    got = await call(client, "fino_get_answer", conversation_id=cid)
    answer = got.get("answer") or ""
    # An apology can mention receivables too, so ask for amounts (or a plain "no open ...").
    record(bool(re.search(r"receivable|invoice", answer, re.I))
           and bool(re.search(r"\d\.\d{2}\b|\bno (open|outstanding)\b", answer, re.I)),
           f"the run's answer lists receivables with amounts ({len(answer)} characters) {error(got)}")


async def live() -> None:
    name = f"e2e routine {int(time.time())}"
    async with connect(writes=True) as client:
        rid = ""
        try:
            print("\n# 1. Create")
            rid = await create(client, name)
            if rid:
                await check_created(client, rid, name)
                await check_refusals(client, name)
                print("\n# 2. Edit")
                await edit(client, rid, name + " edited")
                print("\n# 3. Watch the results")
                await watch(client, rid)
        finally:
            print("\n# 4. Delete")
            # By name too, in case create made one but its answer was lost.
            mine = {rid} if rid else set()
            try:
                mine |= {r for r, row in (await listed(client)).items() if row.get("name", "").startswith(name)}
            except RuntimeError as exc:
                record(False, f"could not list routines to clean up: {exc}")
            for each in mine:
                out = await tool(client, "fino_delete_routine", routine_id=each)
                record(out.get("deleted") is True, f"delete answers deleted {error(out)}")
                record(refused(await tool(client, "fino_get_routine", routine_id=each), "doesn't exist"),
                       "get refuses after the delete")
                record(each not in await listed(client), "it is gone from the list")


async def main() -> int:
    if not WORKSTREAM:
        raise SystemExit("Set ADOPT_E2E_WORKSTREAM.")
    if await writes_off():
        await live()
    else:
        note("routines are not enabled for this organisation: the four live scenarios are BLOCKED")
        async with connect(writes=True) as client:
            await not_enabled(client, writes=True)
    return finish()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
